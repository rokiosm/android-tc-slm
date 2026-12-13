"""Train round two or bilingual round three with the same Execute QLoRA trainer."""
import argparse
from collections import Counter
import math
from pathlib import Path
import random
import shutil
import time

from android_slm.decision import decision_request, decision_status, localized_decision_request
from android_slm.denoising import format_sample
from android_slm.evidence import ANDROIDWORLD, EXECUTE_SPLIT, check_hash, read_jsonl, sha, text_rows, visual_rows, write_json
from android_slm.layout import DATASETS, DEFAULT_BASE, MODEL_CHECKPOINTS, RESULTS
from android_slm.model import EVAL_IMAGE_SIZE, GIB, MemoryGuard, enable_local_runtime, open_engine, quantize_language, read_image

SEED = 42
MODES = ("clm", "span", "fim", "suffix", "extreme")


def training_inputs(experiment):
    if experiment == "round2":
        files = {path.name: sha(path) for path in EXECUTE_SPLIT.glob("*.jsonl")}
        files.update({f"androidworld/{name}": sha(ANDROIDWORLD / name)
                      for name in ("train-inputs.jsonl", "train-labels.jsonl")})
        return visual_rows("train") + text_rows(), visual_rows("validation"), files

    root = DATASETS / "bilingual" / "fit"
    splits = {}
    files = {}
    for name in ("train", "validation"):
        path = root / f"{name}.jsonl"
        files[path.name] = sha(path)
        visual, text = [], []
        for row in read_jsonl(path):
            if row["image"] is None:
                text.append(row)
                continue
            image = (root / row["image"]).resolve()
            if not image.is_relative_to(root / "evidence"):
                raise ValueError(f"Image path is outside the evidence directory: {row['id']}")
            check_hash(image, row["sha256"])
            visual.append({**row, "image": image})
        splits[name] = visual + text
    return splits["train"], splits["validation"], files


def train(base, parent_checkpoint, output, experiment):
    enable_local_runtime()
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_flatten, tree_map, tree_unflatten
    from vision_decision.jev_api import to_request_with_plan, to_response
    from vision_decision.scoring import compile_question, key, result_from_logits

    start = time.monotonic()
    guard = MemoryGuard()
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < 5 * GIB:
        raise RuntimeError("Insufficient disk space for the training run")

    train, validation, hashes = training_inputs(experiment)
    make_decision = localized_decision_request if experiment == "round3" else decision_request
    assert {row["group"] for row in train}.isdisjoint(row["group"] for row in validation)
    assert {row.get("sha256") for row in train}.isdisjoint(row["sha256"] for row in validation)
    rng = random.Random(SEED)
    rng.shuffle(train)
    output.mkdir(parents=True)
    write_json(output / "manifest.json", {"experiment": experiment, "data_sha256": hashes, "seed": SEED,
                                 "splits": {name: dict(Counter(row["source"] for row in rows))
                                            for name, rows in (("train", train), ("validation", validation))},
                                 "base_4bit_group_size": 64, "epochs": 1,
                                 "mlx_cache_limit_mib": 128, "validation_input_buffer": 1,
                                 "lora_learning_rate": 3e-6, "readout_learning_rate": 1.5e-6,
                                 "gradient_clip": 1, "wrong_true_loss_weight": 0.35,
                                 "auxiliary_gradient_weight": 0.15,
                                 "training_image_max_px": [448, 896], "validation_image_max_px": [720, 1280],
                                 "parent_hashes": {name: sha(parent_checkpoint / name) for name in
                                                   ("adapters.safetensors", "decision_readout.safetensors")}})
    mx.random.seed(SEED)
    engine = open_engine(base, parent_checkpoint, 4096)
    mx.set_cache_limit(128 * 1024**2)
    model = engine.model
    for layer in model.language_model.model.layers:
        if not layer.is_linear:
            layer.self_attn.rotary_emb.fused_apply = False
    quantize_language(model)
    model.decision_readout = nn.Linear(engine.readout.shape[1], engine.readout.shape[0], bias=False)
    model.decision_readout.weight = engine.readout.astype(mx.float32)
    initial = {k: v.astype(mx.float32) for k, v in tree_flatten(model.trainable_parameters())}
    assert all(k == "decision_readout.weight" or k.endswith((".lora_a", ".lora_b")) for k in initial)
    model.update(tree_unflatten(list(initial.items())))
    mx.eval(initial)

    def prepare(row, fit):
        payload, field, criteria = make_decision(row["request"], explicit_unknown=True)
        request, plan = to_request_with_plan(payload, max_options=engine.max_options)
        header, choices, texts = compile_question(request.fields[0], request.state, engine.prompt_layout)
        picture = None
        if row["image"] is not None:
            picture = read_image(row["image"], (448, 896) if fit else EVAL_IMAGE_SIZE)
        codes = engine._labels(header, len(choices), int(picture is not None))
        prompt = header + "\n".join(f"{c}: {line}" for c, line in zip(codes, texts, strict=True))
        ids, pixels, mask, inputs, info = engine._prepare(picture, prompt, codes)
        features = engine._image_features(pixels, inputs) if pixels is not None else None
        embedded = model.get_input_embeddings(ids, pixels, mask=mask, cached_image_features=features, **inputs)
        mx.eval(embedded.inputs_embeds, embedded.position_ids)
        answer = "UNVERIFIED" if row["gold"] == "UNKNOWN" else row["gold"]
        keys = [key(value) for value, _ in choices]
        return (ids, embedded.inputs_embeds, embedded.position_ids, mx.array(info["readout_indices"]),
                mx.array([keys.index(answer)]), keys.index("TRUE")), (request, plan, field, criteria, choices, info, answer)

    def logits(network, ids, embeds, positions, indices):
        features = network.language_model.model(ids, inputs_embeds=embeds, position_ids=positions)
        return features[0, -1].astype(mx.float32) @ network.decision_readout.weight[indices].T

    def loss_fn(network, ids, embeds, positions, indices, target, done):
        scores = logits(network, ids, embeds, positions, indices)
        token_loss = nn.losses.cross_entropy(scores[None, :], target, reduction="mean")
        p_done = mx.softmax(scores)[done]
        unsafe = mx.where(target[0] == done, 0, p_done)
        return token_loss + 0.35 * unsafe

    # Verify the forward route against the installed engine on one visual input.
    row = validation[0]
    inputs, (request, _plan, _field, _criteria, choices, _info, _answer) = prepare(row, False)
    comparison = read_image(row["image"])
    model.eval()
    direct, _ = engine.score(comparison, request.fields[0], request.state)
    candidate = logits(model, *inputs[:4]).tolist()
    reference = [direct.raw_logits[key(value)] for value, _ in choices]
    if max(abs(a - b) for a, b in zip(candidate, reference, strict=True)) > 0.15:
        raise RuntimeError(f"Training and inference logits disagree: {candidate} / {reference}")

    del inputs, comparison, direct
    mx.clear_cache()

    def evaluate():
        model.eval()
        scores = []
        for row in validation:
            guard.check()
            inputs, (request, plan, field, criteria, choices, info, answer) = prepare(row, False)
            result = result_from_logits(choices, logits(model, *inputs[:4]).tolist(), info["choice_token_ids"])
            response = to_response(request, [result], plan=plan)["answers"][field]
            status = decision_status(response, criteria)
            choice = response["choice"]
            if result.status == "abstained" or choice in ("UNKNOWN", "UNVERIFIED"):
                status, choice = "ABSTAINED", "UNKNOWN"
            scores.append({"id": row["id"], "gold": row["gold"], "choice": choice,
                           "accepted": status == "ACCEPTED", "confidence": response["confidence"],
                           "loss": -math.log(max(result.scores[answer], 1e-12))})
        metrics = {
            "correct": sum(s["choice"] == s["gold"] for s in scores),
            "false_done": sum(s["accepted"] and s["choice"] == "TRUE" and s["gold"] != "TRUE" for s in scores),
            "true_done": sum(s["accepted"] and s["choice"] == s["gold"] == "TRUE" for s in scores),
            "right_unknown": sum(s["choice"] == s["gold"] == "UNKNOWN" for s in scores),
            "mean_loss": sum(s["loss"] for s in scores) / len(scores),
        }
        mx.clear_cache()
        return metrics, scores

    def rank(metrics):
        return (-metrics["false_done"], metrics["true_done"], metrics["right_unknown"], -metrics["mean_loss"])

    def save_candidate():
        target = output / "candidate"
        target.mkdir(exist_ok=True)
        weights = dict(tree_flatten(model.trainable_parameters()))
        pairs = {"adapters.safetensors": {k: v for k, v in weights.items() if k != "decision_readout.weight"},
                 "decision_readout.safetensors": {"weight": weights["decision_readout.weight"]}}
        expected_head = set(mx.load(str(parent_checkpoint / "decision_readout.safetensors")))
        if set(pairs["decision_readout.safetensors"]) != expected_head:
            pairs["decision_readout.safetensors"] = {next(iter(expected_head)): weights["decision_readout.weight"]}
        assert set(pairs["adapters.safetensors"]) == set(mx.load(str(parent_checkpoint / "adapters.safetensors")))
        for name, values in pairs.items():
            mx.save_safetensors(str(target / name), values)
        for name in ("adapter_config.json", "decision_readout.json"):
            shutil.copy2(parent_checkpoint / name, target / name)

    before, before_rows = evaluate()
    trajectory = [{"step": 0, "validation": before}]
    write_json(output / "validation-before.json", before_rows)
    write_json(output / "trajectory.json", trajectory)
    print("Validation step 0", before, flush=True)
    best = None
    tokenizer = engine.processor.tokenizer

    def encode(value):
        return tokenizer.encode(value, add_special_tokens=False)

    def restore(network, ids, targets, first):
        positions = mx.broadcast_to(mx.arange(ids.shape[1])[None, None, :], (3, 1, ids.shape[1]))
        features = network.language_model.model(ids, position_ids=positions)
        weight = network.language_model.model.embed_tokens.weight
        values = (features[0, first:] @ weight.T).astype(mx.float32)
        return nn.losses.cross_entropy(values, targets, reduction="mean")

    choice_grad = nn.value_and_grad(model, loss_fn)
    restore_grad = nn.value_and_grad(model, restore)
    optimizer = optim.AdamW(learning_rate=3e-6, weight_decay=0)
    head_optimizer = optim.AdamW(learning_rate=1.5e-6, weight_decay=0)
    loss_history, auxiliary = [], Counter()
    text_seen = 0
    for step, row in enumerate(train, 1):
        guard.check()
        model.train()
        features, _ = prepare(row, True)
        loss, gradients = choice_grad(model, *features)
        loss_history.append(loss.item())
        if row["image"] is None:
            text_seen += 1
            if text_seen % 5 == 0:
                tokens = encode("\n".join(row["request"]["state"].values()))
                mode = MODES[sum(auxiliary.values()) % len(MODES)]
                prefix, continuation = format_sample(mode, tokens, encode, tokenizer.eos_token_id, SEED + step)
                extra_loss, extra = restore_grad(model, mx.array([prefix + continuation[:-1]]),
                                                 mx.array(continuation), len(prefix) - 1)
                if not math.isfinite(extra_loss.item()):
                    raise RuntimeError("Invalid auxiliary loss")
                gradients = tree_map(lambda a, b: a + 0.15 * b, gradients, extra)
                auxiliary[mode] += 1
        gradients, norm = optim.clip_grad_norm(gradients, 1.0)
        if not math.isfinite(loss_history[-1]) or not 0 < norm.item() < math.inf:
            raise RuntimeError(f"Invalid gradient at step {step}")
        head = {"decision_readout": gradients.pop("decision_readout")}
        optimizer.update(model, gradients)
        head_optimizer.update(model, head)
        mx.eval(model.trainable_parameters(), optimizer.state, head_optimizer.state)
        if step % 8 == 0 or step == len(train):
            mx.clear_cache()
            print(f"Training {step}/{len(train)} latest loss {loss_history[-1]:.3f}", flush=True)
        if step in (len(train) // 2, len(train)):
            check, rows = evaluate()
            trajectory.append({"step": step, "validation": check, "train_loss": sum(loss_history) / step})
            write_json(output / "trajectory.json", trajectory)
            print("Validation step", step, check, flush=True)
            if best is None or rank(check) > rank(best["validation"]):
                best = trajectory[-1]
                save_candidate()
                write_json(output / "validation-candidate.json", rows)

    changed = {}
    for name in ("adapters.safetensors", "decision_readout.safetensors"):
        previous = mx.load(str(parent_checkpoint / name))
        candidate = mx.load(str(output / "candidate" / name))
        changed[name] = sum(bool(mx.any(previous[k].astype(mx.float32) != candidate[k]).item()) for k in previous)
        assert changed[name] > 0
    write_json(output / "summary.json", {"selected_trained_step": best["step"],
                                "beats_parent_on_validation": rank(best["validation"]) > rank(before),
                                "trajectory": trajectory, "auxiliary_objectives": dict(auxiliary),
                                "trainable_parameters": sum(value.size for value in initial.values()),
                                "changed_tensors": changed, "peak_mlx_gib": mx.get_peak_memory() / GIB,
                                "minimum_available_gib": guard.minimum_free / GIB,
                                "swap_growth_gib": guard.max_swap / GIB, "seconds": time.monotonic() - start})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--experiment", choices=("round2", "round3"), default="round2")
    parser.add_argument("--parent-checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or RESULTS / "reruns" / args.experiment
    parent = args.parent_checkpoint or MODEL_CHECKPOINTS["specialized" if args.experiment == "round2" else "round2"]
    if output.exists():
        parser.error(f"The output already exists: {output}")
    train(args.base, parent, output, args.experiment)


if __name__ == "__main__":
    main()
