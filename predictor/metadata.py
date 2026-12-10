import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def read_metadata():
    path = Path(__file__).with_name("ml_models") / "model_metadata.json"
    return json.loads(path.read_text(encoding="utf-8"))
