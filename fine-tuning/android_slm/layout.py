from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
PROJECT = CODE.parent
DATASETS = PROJECT / "datasets"
RESULTS = PROJECT / "results"
CHECKPOINTS = CODE / "checkpoints"
DEFAULT_BASE = CODE / "base"
BASE_REPO = "Qwen/Qwen3.5-2B"
BASE_REVISION = "15852e8c16360a2fea060d615a32b45270f8a8fc"
MODEL_CHECKPOINTS = {
    "qwen": None,
    "imajev": CHECKPOINTS / "public-imajev",
    "specialized": CHECKPOINTS / "round1",
    "round2": CHECKPOINTS / "round2",
    "round3": CHECKPOINTS / "round3",
}
