import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
for k in ("META_API_KEY", "MODEL_API_KEY", "MODEL_API_BASE"):
    os.environ.pop(k, None)
