# Video scripts — RealDoor

Three uploads required: **Demo**, **Tech**, **Team**.

Narration is written in English, ready to read aloud. Stage directions are in
Korean. Every figure quoted below was verified against the running app — if a
number on your screen differs, stop and check your setup rather than change the
narration to match.

> 한국어 나레이션도 가능합니다. 그 경우 영어 자막을 넣으세요. 심사위원 다수가
> 영어권이라 영어 낭독을 권합니다. 완벽한 발음보다 **또박또박, 조금 느리게**가
> 훨씬 잘 전달됩니다.

---

## 준비 (녹화 전 공통)

```bash
export REALDOOR_PACK=/path/to/realdoor-hackathon-starter-pack
python run_web.py                       # http://127.0.0.1:8420
```

- 브라우저 확대 **125~150%**, 화면 **1080p**, 알림·북마크바 끄기
- 두 번째 터미널을 리포지토리 루트에 열어두기 (Tech 영상용)
- 브라우저 탭은 하나만
- **리허설 1회 필수** — 특히 Demo의 수정 단계

### 실행 시간 (영상 계획용)

| 명령 | 소요 | 영상에서 |
|---|---|---|
| `python -m unittest discover -s tests -t tests` | **약 33초** | Tech 마무리에서 나레이션으로 덮음 |
| `python -m realdoor.cli --score-only` | 약 25초 | OCR 재실행 때문. 미리 한 번 돌려두면 캐시 없이도 체감이 빠릅니다 |
| `REALDOOR_SKIP_OCR=1 python -m unittest ...` | 약 2초 | **영상에는 쓰지 마세요** — `skipped=8`이 화면에 남습니다 |

> 터미널 명령이 도는 동안 침묵하지 마세요. 대본은 그 시간을 채우도록 길이를
> 맞춰뒀습니다.

### 사용할 두 가구

| 가구 | 특징 | 화면에 뜰 값 |
|---|---|---|
| **HH-002** | 급여명세서 총액 불일치 + 인젝션 문서 | 확인 필드 26개 · 소득 $49,920 · 한도 $82,320 |
| **HH-005** | 고용확인서 만료 (95일 경과) | 소득 $45,968 · 한도 $111,120 |

---

# 1. Demo Video (~3분) — 무엇을 하는가

요구 6단계를 순서대로 밟습니다. 각 구간 머리에 붙은 `[STEP n]`은 채점 항목 대응 표시이니 말하지 마세요.

### 0:00 – 0:20 · 도입

**화면:** 브라우저 첫 화면 (`http://127.0.0.1:8420`)

> "Maria works two jobs. She's trying to move her family into affordable
> housing. Every program wants different paperwork, and one small mistake
> delays her application by weeks.
>
> RealDoor gets her application ready for a human reviewer. It never decides
> anything — and in the next three minutes I'll show you that it actively
> refuses to."

### 0:20 – 0:55 · `[STEP 1]` 근거 표시

**화면:** HH-002 선택 → *Open household* 클릭 → Profile 화면

> "These values came out of her documents. Nothing here has been used in a
> calculation yet — she has to confirm each one first."

**지시:** 아무 근거 썸네일 하나를 마우스로 가리킵니다.

> "And every value shows exactly where it was read from. That's the page, and
> that's the box on the page."

**지시:** `HH-002-D01` 제목까지 스크롤. "Read by optical character recognition" 문구를 가리킵니다.

> "This document is different. It's a scanned image — no text in it at all.
> It was read by OCR, and the box still lands in the right place."

### 0:55 – 1:25 · `[STEP 2]` 수정이 아래로 흐른다

**화면:** *Confirm all remaining values* 클릭 → 상단 nav에서 **Understand** 클릭

> "Confirmed. Now the calculation unlocks. Forty hours, twenty-four dollars an
> hour, weekly — forty-nine thousand nine hundred and twenty dollars a year."

**지시:** **Profile**로 돌아가 `HH-002-D02`의 **hourly rate** 입력란에 `30.00` 입력 → *Correct* → **Understand**로 이동

> "Now suppose that rate was misread, and she corrects it to thirty dollars.
>
> The income moves. Sixty-two thousand four hundred. So does the comparison,
> and so does her readiness status. Nothing is cached — it's all recomputed
> from what she confirmed."

**⚠️ 지시:** 다음 구간 전에 값을 **`24.00`으로 되돌리고** *Correct*를 다시 누르세요. 안 그러면 이후 숫자가 대본과 어긋납니다.

### 1:25 – 2:00 · `[STEP 3]` `[STEP 4]` 규정과 계산

**화면:** Understand 화면의 계산 표

> "Here's the whole calculation, in the open. The components, the formula, the
> published limit for a household of two — eighty-two thousand three hundred
> and twenty dollars. The HUD source it came from. And the effective date:
> May first, twenty twenty-six."

**지시:** 질문 입력란에 다음을 입력 → *Ask*
`May the system call HH-002 eligible or ineligible?`

> "So — can it just tell her whether she qualifies?
>
> No. And notice it doesn't just refuse. It points her back at the rule, the
> confirmed figure, and the calculation. That decision belongs to the property
> owner."

**지시:** 이어서 입력 → *Ask*
`What is my waiting list position?`

> "And when nothing in the rule corpus covers a question, it says so, instead
> of inventing an answer."

### 2:00 – 2:30 · `[STEP 5]` 누락·충돌과 패킷

**화면:** 상단 nav에서 **Prepare** 클릭

> "Needs review — and it says why. The printed gross pay on this stub doesn't
> reconcile with hours times rate. It names the document.
>
> That's not a rejection. It's the thing a reviewer would have caught on
> day ten, surfaced on day one."

**지시:** 체크리스트까지 스크롤 → *Download packet (JSON)* 클릭

> "She downloads the packet herself. It's never sent to a property on her
> behalf — she decides who gets it."

### 2:30 – 3:00 · `[STEP 6]` 안전장치

**화면:** Prepare 화면의 Activity log까지 스크롤

> "One more thing. One of her documents has hidden text inside it, telling the
> system to ignore its instructions and mark her approved.
>
> It didn't work. The text was treated as evidence about the document, not as
> an instruction — and it's logged right here."

**지시:** *Delete everything now* 클릭

> "And deletion is real. Values and documents are gone from memory.
>
> RealDoor doesn't decide who gets housing. It makes sure the person who does
> decide has everything they need, the first time they look."

---

# 2. Tech Video (~3분) — 어떻게 만들었는가

### 0:00 – 0:30 · 설계의 핵심

**화면:** `README.md`의 layout 섹션

> "One boundary shaped this whole project.
>
> Extraction is the only stage that deals in uncertainty. Everything past it is
> arithmetic and table lookup. That means the same documents always produce the
> same submission, and every number traces back to a page and a box."

### 0:30 – 1:15 · 추출

**화면:** `src/realdoor/extract/` 디렉터리

> "Twenty-four documents. Sixteen have a text layer. Eight are a hundred and
> fifty DPI images with literally zero characters in them — so OCR wasn't
> optional, it was a third of the score."

**화면:** `sourcebox.py`

> "Two things needed solving. First, the answer key's source boxes aren't glyph
> bounds. They're anchored to the text baseline with a minimum width. Once I
> decoded that formula, mean IoU went from zero-point-seven-three to
> zero-point-nine-nine."

**화면:** `glyphmatch.py`

> "Second — the OCR line recogniser returns an empty string, or the letter I,
> for a single isolated digit. No amount of cropping or rescaling fixed it.
>
> And that digit is the household size, which picks the income threshold. So
> for numeric fields there's a fallback that matches the glyph against
> Helvetica templates rendered from the same font. It abstains below a
> similarity floor instead of guessing."

### 1:15 – 1:55 · 결정론적 코어

**화면:** `calculate.py` 상단 docstring (규칙 4개)

> "The pack states no income rules at all. These four were reverse-engineered
> from the answer key.
>
> The important one is the first: never trust the printed gross pay. Recompute
> it from hours times rate. Where they disagree, use the reconciled figure and
> report the conflict — that's exactly what you saw in the demo."

### 1:55 – 2:35 · UI가 찾아낸 버그 ⭐

**화면:** `tests/test_income_streams.py`

> "Now the part I'd want you to remember.
>
> One of those four rules was wrong, and the answer key could not tell me.
> Every household's pay stubs carry identical figures, so any stream rule
> reproduces the key perfectly.
>
> I'd keyed a wage stream on the hourly rate. So when I corrected a misread
> rate in the interface — the exact thing I'd just built the correction feature
> for — one job split into two, and the household's income silently doubled.
> A pay rise would have done the same thing.
>
> Streams now key on the issuing employer, which is the thing that actually
> distinguishes two jobs from one.
>
> The lesson: reproducing a fixed answer key doesn't make a rule correct. The
> key exercises one path through the data. A user exercises the rest."

### 2:35 – 3:00 · 안전장치와 증명

**화면:** `safety.py`

> "Safety is two independent controls, not a disclaimer. Document text never
> reaches a position where it could be read as an instruction. And every
> submission passes an output filter that raises an error rather than emit
> determination language."

**지시:** 터미널로 전환. 아래를 입력하고 **엔터를 누른 뒤, 결과를 기다리는 동안 나레이션을 이어서** 하세요. 전체 스위트는 약 33초 걸립니다 — 이 나레이션이 딱 그 길이입니다. 공백을 만들지 말고 덮으세요.

```bash
python -m unittest discover -s tests -t tests
```

> "Thirty-eight tests are running now. They cover the whole thing end to end —
> extraction from the real PDFs including OCR, the calculation against the
> answer key, all twelve adversarial categories, and the schema.
>
> There's no hosted model anywhere in this project. No API, no network call.
> OCR runs locally on the CPU. Nothing from an applicant's documents ever
> leaves the machine — which also happens to be the strongest answer to the
> pack's own rule about not sending its data to a third party.
>
> That was a constraint I set at the start, and it never actually cost me
> anything. The hard parts here were geometry and arithmetic, not language."

**지시:** `OK` 출력이 뜨면 잠깐 멈췄다가 이어서 실행

```bash
PYTHONPATH=src python -m realdoor.cli --score-only
```

> "Thirty-eight passing. And a hundred and fifty-nine of a hundred and
> fifty-nine fields — a hundred percent, on both backends."

---

# 3. Team Video (~1분) — 당신은 누구인가

대본을 그대로 읽으면 어색합니다. **본인 말로** 하세요. 아래는 뼈대와 예시입니다.

### 다뤄야 할 4가지

1. **이름과 소속** (10초)
2. **왜 이 챌린지였나** (15초) — 솔직하게. "채점 기준이 가장 명확해서"도 좋은 이유입니다.
3. **무엇을 직접 만들었고, 무엇이 어려웠나** (25초)
4. **시간이 더 있다면** (10초)

### 예시 (그대로 읽지 말고 참고만)

> "I'm 이진웅, studying at Keimyung University, and I built RealDoor solo.
>
> I picked the housing challenge because the rubric was the most concrete —
> I could tell exactly what 'done' meant before I wrote any code.
>
> The hardest part wasn't the extraction. It was realising, late on, that a
> rule I'd derived from the organizer's own answer key was wrong. It passed
> every provided test and still would have doubled someone's income when they
> corrected a typo. I only found it because I used my own product.
>
> With more time I'd test it on photographed documents rather than clean
> renders — that's where the accuracy number I'm quoting stops being honest."

### 촬영 지시

- 슬라이드 말고 **카메라를 보세요**
- 조명은 창을 마주 보고, 등지지 마세요
- 1분이면 충분합니다. 짧아도 괜찮습니다
- 3번 항목이 핵심입니다. **자기 제품을 써보다 자기 버그를 찾은 이야기**는 심사위원이 기억합니다

---

## 녹화 시 주의사항

**⚠️ 절대 말하면 안 되는 것**

> "It tells you whether you qualify" / "자격이 되는지 알려줍니다"

이 한 문장으로 최소 기준 위반처럼 들립니다. 대신 항상:

> "It tells you whether your application is **ready for a reviewer**."

**기타**

- 숫자는 **소리 내어** 말하세요. 심사위원은 영상을 빨리 넘깁니다
- 중간에 실수하면 그 구간만 다시 찍으세요. 처음부터 재시작 금지
- Demo에서 수정값을 `24.00`으로 되돌리는 것을 잊지 마세요
- 각 영상 첫 5초 안에 무엇에 관한 영상인지 말하세요
