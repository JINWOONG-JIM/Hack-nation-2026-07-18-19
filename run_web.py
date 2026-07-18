"""Start the RealDoor renter journey: python run_web.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from realdoor import config  # noqa: E402

try:
    config.ensure_pack()
except config.PackNotFound as exc:
    sys.exit(str(exc))

import uvicorn  # noqa: E402

if __name__ == "__main__":
    print("RealDoor journey: http://127.0.0.1:8420")
    uvicorn.run("realdoor.web.app:app", host="127.0.0.1", port=8420)
