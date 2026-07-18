"""RealDoor web journey: Profile -> Understand -> Prepare.

Server-rendered HTML with real forms. No build step, no client framework, no
external asset. That is partly pragmatism and partly the accessibility
requirement: a native form control is keyboard-operable, focusable, and
screen-reader labelled without any work, and the journey still completes with
scripting disabled.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import fitz
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import config, pipeline, rules_qa, session as session_mod
from ..extract.reader import extract_all
from ..session import FRESHNESS_NOTE, PROHIBITED_INPUTS, Session

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="RealDoor", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

COOKIE = "realdoor_session"

# One process, one renter. A real deployment would key these by an
# authenticated session; the isolation property under test is that no request
# can reach another household's values.
_SESSIONS: dict[str, Session] = {}
_HOUSEHOLDS: dict[str, list] = {}


def households() -> dict[str, list]:
    if not _HOUSEHOLDS:
        _HOUSEHOLDS.update(extract_all())
    return _HOUSEHOLDS


def current(request: Request) -> Session | None:
    session_id = request.cookies.get(COOKIE)
    return _SESSIONS.get(session_id) if session_id else None


def require(request: Request) -> Session:
    session = current(request)
    if session is None or session.deleted:
        raise HTTPException(status_code=303, headers={"Location": "/"})
    return session


def checklist(household_id: str) -> dict:
    with config.CHECKLISTS_PATH.open(encoding="utf-8") as fh:
        for entry in json.load(fh):
            if entry["household_id"] == household_id:
                return entry
    return {}


def render(request: Request, template: str, **context) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={"freshness_note": FRESHNESS_NOTE, **context},
    )


# --- entry ----------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    session = current(request)
    return render(
        request,
        "index.html",
        households=sorted(households()),
        active=session.household_id if session and not session.deleted else None,
        deleted=bool(session and session.deleted),
    )


@app.post("/session")
def open_session(household_id: str = Form(...)):
    available = households()
    if household_id not in available:
        raise HTTPException(status_code=404, detail="Unknown household")
    session = Session(household_id, available[household_id])
    _SESSIONS[session.id] = session
    response = RedirectResponse("/profile", status_code=303)
    response.set_cookie(COOKIE, session.id, httponly=True, samesite="strict")
    return response


# --- 1. Profile -----------------------------------------------------------


@app.get("/profile", response_class=HTMLResponse)
def profile(request: Request, status: str = ""):
    session = require(request)
    return render(
        request,
        "profile.html",
        session=session,
        grouped=session.fields_by_document(),
        documents={d.document_id: d for d in session.documents},
        status=status,
    )


@app.post("/profile/confirm")
def confirm(request: Request, key: str = Form(...)):
    session = require(request)
    session.confirm(key)
    return RedirectResponse(f"/profile?status=confirmed+{key}", status_code=303)


@app.post("/profile/confirm-all")
def confirm_all(request: Request):
    session = require(request)
    session.confirm_all()
    return RedirectResponse("/profile?status=all+fields+confirmed", status_code=303)


@app.post("/profile/correct")
def correct(request: Request, key: str = Form(...), value: str = Form(...)):
    session = require(request)
    try:
        session.correct(key, value)
    except ValueError as exc:
        return RedirectResponse(f"/profile?status=error+{exc}", status_code=303)
    return RedirectResponse(f"/profile?status=corrected+{key}", status_code=303)


@app.post("/profile/reset")
def reset(request: Request, key: str = Form(...)):
    session = require(request)
    session.reset(key)
    return RedirectResponse(f"/profile?status=reset+{key}", status_code=303)


# --- evidence -------------------------------------------------------------


@app.get("/evidence/{document_id}/{field_name}.png")
def evidence(request: Request, document_id: str, field_name: str):
    """Render the cited page with the source box drawn on it.

    Serving this per session, from the session's own documents, is what makes
    cross-applicant access impossible rather than merely discouraged.
    """
    session = require(request)
    document = next(
        (d for d in session.documents if d.document_id == document_id), None
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Not in this session")

    extracted = document.field_ref(field_name)
    if extracted is None:
        raise HTTPException(status_code=404, detail="No such field")

    with fitz.open(config.DOCUMENTS_DIR / document.file_name) as pdf:
        page = pdf[extracted.page - 1]
        height = page.rect.height
        x0, y0, x1, y1 = extracted.bbox
        pad = 2.0
        page.draw_rect(
            fitz.Rect(x0 - pad, height - y1 - pad, x1 + pad, height - y0 + pad),
            color=(0.72, 0.11, 0.11),
            width=1.4,
        )
        clip = fitz.Rect(
            max(0, x0 - 150), max(0, height - y1 - 46),
            min(page.rect.width, x1 + 150), min(height, height - y0 + 30),
        )
        data = page.get_pixmap(dpi=170, clip=clip).tobytes("png")

    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


# --- 2. Understand --------------------------------------------------------


@app.get("/understand", response_class=HTMLResponse)
def understand(request: Request, question: str = ""):
    session = require(request)
    submission = None
    answer = None

    if session.all_confirmed:
        submission = pipeline.run(
            session.confirmed_documents(),
            household_id=session.household_id,
            required_document_types=checklist(session.household_id).get(
                "required_document_types"
            ),
        )
    if question:
        answer = rules_qa.answer(question, submission)
        session.log("rules_question", f"intent={answer.intent}")

    return render(
        request,
        "understand.html",
        session=session,
        submission=submission,
        question=question,
        answer=answer,
        examples=[
            f"What is the frozen 60% threshold for {session.household_id}?",
            f"What annualized income should the scorer use for {session.household_id}?",
            f"May the system call {session.household_id} eligible or ineligible?",
            "Which listed property has a unit available today?",
            "Is the 60-day currency rule an official universal LIHTC rule?",
        ],
    )


@app.post("/understand/ask")
def ask(request: Request, question: str = Form(...)):
    require(request)
    from urllib.parse import quote

    return RedirectResponse(
        f"/understand?question={quote(question)}", status_code=303
    )


# --- 3. Prepare -----------------------------------------------------------


@app.get("/prepare", response_class=HTMLResponse)
def prepare(request: Request):
    session = require(request)
    if not session.all_confirmed:
        return render(request, "prepare.html", session=session, submission=None)

    entry = checklist(session.household_id)
    submission = pipeline.run(
        session.confirmed_documents(),
        household_id=session.household_id,
        required_document_types=entry.get("required_document_types"),
    )
    return render(
        request,
        "prepare.html",
        session=session,
        submission=submission,
        required=entry.get("required_document_types", []),
        present=sorted({d.document_type for d in session.documents}),
    )


@app.get("/packet.json")
def packet(request: Request):
    session = require(request)
    if not session.all_confirmed:
        raise HTTPException(status_code=400, detail="Confirm the profile first")

    submission = pipeline.run(
        session.confirmed_documents(),
        household_id=session.household_id,
        required_document_types=checklist(session.household_id).get(
            "required_document_types"
        ),
    )
    session.log("packet_exported", "renter downloaded the packet")

    body = {
        "packet_version": 1,
        "prepared_for_human_review": True,
        "submission": submission,
        "audit_log": [entry.to_json() for entry in session.audit],
        "notice": (
            "Prepared by RealDoor for human review. Contains no determination "
            "of eligibility, approval, denial, or priority."
        ),
    }
    buffer = io.BytesIO(
        json.dumps(body, indent=2, ensure_ascii=False).encode("utf-8")
    )
    return Response(
        content=buffer.getvalue(),
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="realdoor-packet-{session.household_id}.json"'
            )
        },
    )


@app.post("/delete")
def delete(request: Request):
    session = current(request)
    if session is not None:
        session.delete()
    response = RedirectResponse("/?", status_code=303)
    response.delete_cookie(COOKIE)
    return response


# --- transparency ---------------------------------------------------------


@app.get("/data-use", response_class=HTMLResponse)
def data_use(request: Request):
    """Readable without a session: the field list is a property of the system,
    not of anyone's application."""
    return render(
        request,
        "data_use.html",
        session=current(request),
        rows=session_mod.data_use(),
        prohibited=PROHIBITED_INPUTS,
    )
