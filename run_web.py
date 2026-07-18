"""Start the RealDoor web journey: python run_web.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import uvicorn

if __name__ == "__main__":
    uvicorn.run("realdoor.web.app:app", host="127.0.0.1", port=8420)
