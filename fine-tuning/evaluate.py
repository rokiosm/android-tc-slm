"""Score a fixed screen panel with the selected local model."""
import argparse
import json
from pathlib import Path
import time

from android_slm.decision import decision_request, decision_status, localized_decision_request
from android_slm.evidence import load_panel, sha
from android_slm.layout import DATASETS, DEFAULT_BASE, MODEL_CHECKPOINTS
from android_slm.model import GIB, MemoryGuard, enable_local_runtime, open_engine, quantize_language, read_image


def metrics(rows):
    accepted = [row for row in rows if row["status"] == "ACCEPTED"]
    correct_accepted = sum(row["correct"] for row in accepted)
    return {
        "count": len(rows), "correct": sum(row["correct"] for row in rows),
        "accepted": len(accepted), "accepted_correct": correct_accepted,
        "false_accepted": len(accepted) - correct_accepted,
    }


def score(panel, arm, base, checkpoint, explicit_unknown, *, localize_unknown=False):
    enable_local_runtime()
    import mlx.core as mx
    from vision_decision.jev_api import to_request_with_plan, to_response

    guard = MemoryGuard()
    started = time.monotonic()
    engine = open_engine(base, checkpoint, 8192)
    quantized_linears = quantize_language(engine.model)
    make_decision = localized_decision_request if localize_unknown else decision_request
    result_rows = []
    for position, item in enumerate(panel.rows, 1):
        guard.check()
        picture = read_image(panel.root / item["image"])
        payload, field, criteria = make_decision(item["request"], explicit_unknown)
        request, plan = to_request_with_plan(payload, max_options=engine.max_options)
        prediction, meta = engine.score(picture, request.fields[0], request.state)
        expected_readout = "language_model_rows" if checkpoint is None else "trained_255"
        if meta["readout"] != expected_readout:
            raise ValueError(f"Unexpected model readout for {item['id']}")
        answer = to_response(request, [prediction], plan=plan)["answers"][field]
        status = decision_status(answer, criteria)
        if status == "INVALID_RESPONSE":
            raise ValueError(f"Invalid response for {item['id']}")
        choice = "UNKNOWN" if prediction.status == "abstained" else answer["choice"]
        if choice == "UNVERIFIED":
            choice, status = "UNKNOWN", "ABSTAINED"
        expected = panel.gold[item["id"]]
        result_rows.append({
            "id": item["id"], "task": item["task"], "group": item["group"],
            "gold": expected, "choice": choice, "correct": choice == expected,
            "confidence": answer["confidence"], "status": status,
            "prompt_sha256": meta["template_sha256"], "image_sha256": item["sha256"],
        })
        if position % 10 == 0 or position == len(panel.rows):
            print(f"{arm} {position}/{len(panel.rows)}", flush=True)
    labels = sorted(set(panel.gold.values()))
    return {
        "arm": arm, "panel_sha256": panel.digest, "quantized_linears": quantized_linears,
        "explicit_unknown": explicit_unknown,
        "by_gold": {label: metrics([row for row in result_rows if row["gold"] == label]) for label in labels},
        "overall": metrics(result_rows), "peak_mlx_gib": round(mx.get_peak_memory() / GIB, 3),
        "min_available_gib": round(guard.minimum_free / GIB, 3),
        "seconds": round(time.monotonic() - started, 2),
        "adapter_hashes": {
            filename: sha(checkpoint / filename)
            for filename in ("adapters.safetensors", "decision_readout.safetensors")
        } if checkpoint else {},
        "rows": result_rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=DATASETS / "panels/new-apps")
    parser.add_argument("--arm", choices=MODEL_CHECKPOINTS, required=True)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--checkpoint", type=Path, help="A custom adapter for the selected arm")
    parser.add_argument("--explicit-unknown", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--localized-unknown", action="store_true", help="Match the abstention instruction to the TC language")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.arm == "qwen" and args.checkpoint is not None:
        parser.error("The qwen baseline uses the original model weights")
    if args.output.exists():
        parser.error(f"The output already exists: {args.output}")
    checkpoint = args.checkpoint or MODEL_CHECKPOINTS[args.arm]
    report = score(load_panel(args.panel), args.arm, args.base, checkpoint, args.explicit_unknown,
                   localize_unknown=args.localized_unknown)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(report["overall"])


if __name__ == "__main__":
    main()
