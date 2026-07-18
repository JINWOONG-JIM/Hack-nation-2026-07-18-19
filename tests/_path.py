"""Put src/ on the path for test discovery, and check the pack is reachable.

The pack check runs here rather than in each suite so a fresh checkout fails
with an actionable message instead of an unrelated-looking collection error.
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from realdoor import config  # noqa: E402

config.ensure_pack()
