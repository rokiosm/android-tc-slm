"""Read experiment data and check its evidence before model inference."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from .layout import DATASETS

EXECUTE_SPLIT = DATASETS / "splits/execute-round2"
ANDROIDWORLD = DATASETS / "splits/androidworld"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_json(path, data):
    temporary = path.with_suffix(".pending")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def check_hash(path, expected):
    if sha(path) != expected:
        raise ValueError(f"Evidence hash mismatch for {path}")


@dataclass
class Panel:
    root: Path
    digest: str
    rows: list
    gold: dict


def load_panel(path):
    root = path.resolve()
    manifest = read_json(root / "manifest.json")
    for name in ("panel", "labels", "index"):
        key = f"{name}_sha256"
        if key in manifest:
            check_hash(root / f"{name}.jsonl", manifest[key])
    rows = read_jsonl(root / "panel.jsonl")
    gold = {row["id"]: row["expected"] for row in read_jsonl(root / "labels.jsonl")}
    row_ids = {row["id"] for row in rows}
    if len(rows) != manifest["panel_rows"] or len(row_ids) != len(rows) or row_ids != gold.keys():
        raise ValueError(f"Evaluation inputs and labels do not match in {root}")
    for row in rows:
        image = (root / row["image"]).resolve()
        if not image.is_relative_to(root / "evidence"):
            raise ValueError(f"Image outside the evidence folder for {row['id']}")
        check_hash(image, row["sha256"])
    return Panel(root, manifest["panel_sha256"], rows, gold)


def visual_rows(split):
    labels = {row["id"]: row for row in read_jsonl(EXECUTE_SPLIT / f"{split}-labels.jsonl")}
    rows = read_jsonl(EXECUTE_SPLIT / f"{split}.jsonl")
    if len(rows) < 9 or len(rows) != len(labels) or {item["id"] for item in rows} != labels.keys():
        raise ValueError(f"Missing visual training labels for {split}")
    for row in rows:
        image = EXECUTE_SPLIT / row["image"]
        check_hash(image, row["sha256"])
        label = labels[row["id"]]
        if label["hierarchy_sha256"]:
            check_hash(image.with_suffix(".xml"), label["hierarchy_sha256"])
        row.update(gold=label["expected"], source=label["evidence"], image=image)
    return rows


def text_rows():
    gold = {row["id"]: row["gold"] for row in read_jsonl(ANDROIDWORLD / "train-labels.jsonl")}
    rows = []
    for row in read_jsonl(ANDROIDWORLD / "train-inputs.jsonl"):
        if row["app"] == "Files":
            continue  # Keep the Files app in round-two validation only.
        rows.append({
            "id": row["id"], "group": row["app"], "source": "androidworld_synthetic_text",
            "gold": gold[row["id"]], "request": row["request"], "image": None,
        })
    return rows
