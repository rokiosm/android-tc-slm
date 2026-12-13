"""Compare fixed StoneTC Generation and Execute decisions using local artifacts."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re


TASKS = {"target_binding", "expected_verification"}
STATUSES = {"ACCEPTED", "ABSTAINED", "LOW_CONFIDENCE"}
OUTCOMES = {"TRUE", "FALSE", "UNKNOWN"}
SHA256 = re.compile(r"[a-f0-9]{64}")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def unique_rows(contents, label):
    indexed = {}
    for row in contents:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
            raise ValueError(f"{label}: each row needs a nonempty id")
        if row["id"] in indexed:
            raise ValueError(f"{label}: duplicate sample id")
        indexed[row["id"]] = row
    return indexed


def load_rows(path, expected_hash=None):
    raw = path.read_bytes()
    if expected_hash is not None and hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError(f"{path.name}: content does not match manifest SHA-256")
    return unique_rows((json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()), path.name)


def probability(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


def sha256_text(value):
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


@dataclass(frozen=True)
class Panel:
    digest: str
    threshold: float
    entries: dict


def read_panel(root):
    manifest = load_json(root / "manifest.json")
    files = {}
    for kind in ("panel", "labels", "index"):
        digest = manifest.get(f"{kind}_sha256")
        if not sha256_text(digest):
            raise ValueError(f"manifest.json: {kind}_sha256 required")
        files[kind] = load_rows(root / f"{kind}.jsonl", digest)
    inputs, labels, evidence = (files[kind] for kind in ("panel", "labels", "index"))
    threshold = manifest.get("confidence_threshold", .60)
    if not probability(threshold):
        raise ValueError("manifest.json: confidence_threshold must be between 0 and 1")
    if not inputs or len(inputs) != manifest.get("panel_rows") or inputs.keys() != labels.keys() or inputs.keys() != evidence.keys():
        raise ValueError("panel, references and evidence index must contain the same nonempty sample set")
    entries = {}
    for sample_id, sample in inputs.items():
        meta = evidence[sample_id]
        reference = labels[sample_id].get("expected")
        task = sample.get("task")
        image = sample.get("sha256")
        if task not in TASKS or not isinstance(reference, str) or not reference.strip() or not sha256_text(image):
            raise ValueError(f"{sample_id}: invalid task, reference or image SHA-256")
        if task == "expected_verification" and reference not in OUTCOMES:
            raise ValueError(f"{sample_id}: invalid Execute reference")
        if "image_sha256" in meta and meta["image_sha256"] != image:
            raise ValueError(f"{sample_id}: evidence image does not match input")
        if "screen_support" in meta and type(meta["screen_support"]) is not bool:
            raise ValueError(f"{sample_id}: screen_support must be a verified boolean")
        entries[sample_id] = {
            **meta, "task": task, "image_sha256": image, "reference": reference,
            "app": meta.get("app") or sample.get("group") or "unspecified",
        }
    return Panel(manifest["panel_sha256"], threshold, entries)


def holdout_keys(rows, *, test):
    """Use recorded provenance for disjointness, including repeated screen evidence."""
    keys = {field: set() for field in ("lineage_group", "source_case_id", "image_sha256")}
    allowed = {"test"} if test else {"train", "validation", "development", "regression"}
    for row in rows:
        if row.get("split") not in allowed:
            raise ValueError("holdout check: expected test rows and a train/validation/development/regression index")
        for field in keys:
            value = row.get(field)
            if not isinstance(value, str) or not value.strip() or (field == "image_sha256" and not sha256_text(value)):
                raise ValueError(f"holdout check: {field} is required on every provenance row")
            keys[field].add(value.strip().casefold())
    return keys


def verify_holdout(panel, prior):
    previous = [row for path in prior for row in load_rows(path).values()]
    if not previous:
        raise ValueError("holdout check: prior provenance is empty")
    active, seen = holdout_keys(panel.entries.values(), test=True), holdout_keys(previous, test=False)
    overlap = [field for field in active if active[field] & seen[field]]
    if overlap:
        raise ValueError("holdout check: prior evidence or lineage overlaps test: " + ", ".join(overlap))
    return {"prior_rows": len(previous), "test_rows": len(panel.entries), "verified_fields": list(active)}


def model_rows(path, panel):
    output = load_json(path)
    if output.get("panel_sha256") != panel.digest:
        raise ValueError(f"{path.name}: model rows refer to a different input panel")
    if "confidence_threshold" in output and output["confidence_threshold"] != panel.threshold:
        raise ValueError(f"{path.name}: confidence threshold does not match the panel")
    rows = unique_rows(output.get("rows", []), path.name)
    if rows.keys() != panel.entries.keys():
        raise ValueError(f"{path.name}: prediction sample set does not match the panel")
    fingerprints = {}
    observations = []
    for sample_id, entry in panel.entries.items():
        prediction = rows[sample_id]
        prompt = prediction.get("prompt_sha256")
        image = prediction.get("image_sha256")
        if not sha256_text(prompt) or image != entry["image_sha256"]:
            raise ValueError(f"{path.name}: prompt or same-screen evidence mismatch for {sample_id}")
        if "gold" in prediction and prediction["gold"] != entry["reference"]:
            raise ValueError(f"{path.name}: conflicting reference for {sample_id}")
        choice, status, score = (prediction.get(field) for field in ("choice", "status", "confidence"))
        if not isinstance(choice, str) or not choice.strip() or status not in STATUSES or not probability(score):
            raise ValueError(f"{path.name}: invalid prediction for {sample_id}")
        if entry["task"] == "expected_verification" and choice not in OUTCOMES:
            raise ValueError(f"{path.name}: invalid Execute choice for {sample_id}")
        if (status == "ACCEPTED" and (score <= panel.threshold or choice == "UNKNOWN")
                or status == "LOW_CONFIDENCE" and score > panel.threshold):
            raise ValueError(f"{path.name}: decision status conflicts with the panel threshold for {sample_id}")
        fingerprints[sample_id] = (prompt, image)
        observations.append({**entry, "choice": choice, "accepted": status == "ACCEPTED"})
    return (fingerprints, output.get("explicit_unknown")), observations


def generation(rows):
    missing = [row for row in rows if row["reference"] == "UNKNOWN"]
    return {
        "samples": len(rows),
        "correct": sum(row["choice"] == row["reference"] for row in rows),
        "correct_accepted": sum(row["accepted"] and row["choice"] == row["reference"] for row in rows),
        "wrong_accepted": sum(row["accepted"] and row["choice"] != row["reference"] for row in rows),
        "withheld": sum(not row["accepted"] for row in rows),
        "target_missing": len(missing),
        "target_missing_abstention": sum(row["choice"] == "UNKNOWN" for row in missing),
    }


def execution(rows):
    fulfilled = [row for row in rows if row["reference"] == "TRUE"]
    unfulfilled = [row for row in rows if row["reference"] != "TRUE"]
    guarded = [row for row in rows if "screen_support" in row]

    def completed(row):
        return row["accepted"] and row["choice"] == "TRUE"

    result = {
        "samples": len(rows),
        "correct": sum(row["choice"] == row["reference"] for row in rows),
        "fulfilled": len(fulfilled), "unfulfilled_or_unknown": len(unfulfilled),
        "confirmed": sum(completed(row) for row in fulfilled),
        "false_completed": sum(completed(row) for row in unfulfilled),
    }
    if guarded:
        result["native_guard"] = {
            "fulfilled": sum(row["reference"] == "TRUE" for row in guarded),
            "unfulfilled_or_unknown": sum(row["reference"] != "TRUE" for row in guarded),
            "confirmed": sum(row["reference"] == "TRUE" and completed(row) and row["screen_support"] for row in guarded),
            "false_completed": sum(row["reference"] != "TRUE" and completed(row) and row["screen_support"] for row in guarded),
        }
    return result


def summarize(rows):
    cases = defaultdict(list)
    observations = []
    for row in rows:
        if row["task"] == "target_binding":
            cases[row.get("variant", "observed")].append(row)
        else:
            observations.append(row)
    return {"generation": {key: generation(part) for key, part in sorted(cases.items())},
            "execute": execution(observations)}


def compare(panel, reports, prior=()):
    if len(reports) < 2:
        raise ValueError("use at least two model reports for a paired comparison")
    holdout = verify_holdout(panel, prior) if prior else None
    fingerprints = None
    models = {}
    for name, path in reports.items():
        current, rows = model_rows(path, panel)
        if fingerprints is not None and current != fingerprints:
            raise ValueError(f"{name}: models must see the same prompt, abstention option and image per sample")
        fingerprints = current
        groups = defaultdict(list)
        for row in rows:
            groups[row["app"]].append(row)
        models[name] = summarize(rows) | {"by_app": {app: summarize(part) for app, part in groups.items()}}
    return {"schema_version": "stonetc_slm_phase_eval.v1", "source_panel_sha256": panel.digest,
            "confidence_threshold": panel.threshold, "scope": "holdout_checked" if holdout else "regression_or_demo",
            "holdout_check": holdout, "models": models}


def verify_replay(scripts, replay):
    """Compare the stored generation command and the recorded replay evidence hashes."""
    scripts = scripts.resolve()
    replay = replay.resolve()

    def hash_inside(root, relative):
        if not isinstance(relative, str) or not relative:
            raise ValueError("replay: artifact path is required")
        path = (root / relative).resolve()
        if Path(relative).is_absolute() or not path.is_relative_to(root):
            raise ValueError("replay: artifact path escapes its experiment directory")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    generation = load_json(scripts / "generation.json")
    execution = load_json(replay / "summary.json")
    generated = unique_rows(({**row, "id": row["tc_id"]} for row in generation["rows"]), "generation.json")
    recorded = unique_rows(({**row, "id": row["tc_id"]} for row in execution["results"]), "summary.json")
    if generated.keys() != recorded.keys() or len(generated) != execution["fixed_test_count"]:
        raise ValueError("replay: recorded TC set differs from generation")
    if generation["model"] != execution["producer"]:
        raise ValueError("replay: recorded model differs from generation")

    saved = verified = 0
    for case_id, row in generated.items():
        trace = recorded[case_id]
        if trace["generation_status"] != row["status"]:
            raise ValueError(f"{case_id}: replay generation status mismatch")
        if row["status"] != "SAVED":
            if trace["status"] == "PASS":
                raise ValueError(f"{case_id}: replay pass without a saved command")
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", case_id) or ".." in case_id:
            raise ValueError("replay: invalid case id")
        command = case_id + ".json"
        fingerprint = hash_inside(scripts, command)
        if fingerprint != row["script_sha256"] or load_json(scripts / command)["tc_id"] != case_id:
            raise ValueError(f"{case_id}: saved generation artifact hash or scope mismatch")
        saved += 1
        if trace["status"] != "PASS":
            continue
        if trace["script_sha256"] != fingerprint:
            raise ValueError(f"{case_id}: replay used a different generation artifact")
        for side in ("before", "after"):
            frame = trace[side]
            for key in ("image", "hierarchy"):
                if hash_inside(replay, frame[key]) != frame[f"{key}_sha256"]:
                    raise ValueError(f"{case_id}: replay {side} {key} hash mismatch")
        verified += 1
    return {"planned": len(generated), "saved": saved, "passes_with_matching_saved_command_and_evidence": verified}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("--model", action="append", required=True, metavar="NAME=REPORT.json")
    parser.add_argument("--prior-index", action="append", type=Path, default=[], help="Check test lineage against prior splits")
    parser.add_argument("--scripts", type=Path, help="Local generated commands and generation.json")
    parser.add_argument("--replay", type=Path, help="Local replay evidence and summary.json")
    parser.add_argument("--output", type=Path, help="Write a new summary file. Default writes to stdout.")
    args = parser.parse_args(argv)
    if (args.scripts is None) != (args.replay is None):
        parser.error("use --scripts and --replay together")
    reports = {}
    for spec in args.model:
        name, sep, path = spec.partition("=")
        if not sep or not name.strip() or not path or name in reports:
            parser.error("use unique --model NAME=REPORT.json arguments")
        reports[name] = Path(path)
    try:
        summary = compare(read_panel(args.panel), reports, args.prior_index)
        if args.scripts:
            summary["replay_verification"] = verify_replay(args.scripts, args.replay)
        result = json.dumps(summary, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(result + "\n")
        else:
            print(result)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"evaluation: {error}\n")


if __name__ == "__main__":
    main()
