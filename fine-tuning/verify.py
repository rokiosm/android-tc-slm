"""Check archived model decisions and Appium evidence without loading MLX."""
from collections import defaultdict
import sqlite3

from android_slm.decision import THRESHOLD
from android_slm.evidence import check_hash, load_panel, read_json
from android_slm.layout import DATASETS, MODEL_CHECKPOINTS, RESULTS
from vendor.phase_eval import verify_replay


ARCHIVED_ARMS = ("qwen", "imajev", "specialized", "round2")


def verify_reports(panel_path, directory, filenames, aliases=None):
    panel = load_panel(panel_path)
    aliases = aliases or {}
    inputs = {row["id"]: row for row in panel.rows}
    shared_prompts = None
    reports = {}
    for arm, filename in filenames.items():
        report = read_json(directory / filename)
        assert report["arm"] == arm and report["panel_sha256"] == panel.digest
        assert report["explicit_unknown"]
        rows = {row["id"]: row for row in report["rows"]}
        assert len(rows) == len(report["rows"]) and rows.keys() == inputs.keys()
        prompts = {identifier: row["prompt_sha256"] for identifier, row in rows.items()}
        if shared_prompts is not None:
            assert prompts == shared_prompts
        shared_prompts = prompts
        for identifier, row in rows.items():
            item = inputs[identifier]
            assert row["image_sha256"] == item["sha256"] and row["task"] == item["task"]
            assert row["gold"] == panel.gold[identifier]
            assert row["correct"] == (row["choice"] == row["gold"])
            assert row["status"] != "ACCEPTED" or row["confidence"] > THRESHOLD
        checkpoint = MODEL_CHECKPOINTS[aliases.get(arm,arm)]
        if checkpoint:
            for name, digest in report["adapter_hashes"].items():
                check_hash(checkpoint / name, digest)
        reports[arm] = rows
    return reports


def verify_new_apps():
    directory = RESULTS / "new-apps"
    reports = verify_reports(DATASETS / "panels/new-apps", directory, {arm: f"{arm}.json" for arm in ARCHIVED_ARMS})
    summary = read_json(directory / "results.json")
    for arm, rows in reports.items():
        tasks = defaultdict(list)
        for row in rows.values():
            tasks[row["task"]].append(row)
        for task, evidence in tasks.items():
            metrics = summary["models"][arm][task]
            assert metrics["rows"] == len(evidence)
            assert metrics["top1"] == sum(row["correct"] for row in evidence)
            assert metrics["false_done"] == sum(
                row["gold"] == "FALSE" and row["choice"] == "TRUE" and row["status"] == "ACCEPTED"
                for row in evidence
            )
    return len(reports["round2"])


def verify_appium():
    directory = RESULTS / "emulator"
    reports = verify_reports(DATASETS / "panels/round2-appium", directory, {arm: f"fresh-{arm}.json" for arm in ARCHIVED_ARMS})
    live = read_json(directory / "live/summary.json")
    generation = read_json(directory / "scripts/generation.json")
    saved = {row["tc_id"]: row for row in generation["rows"] if row["status"] == "SAVED"}
    assert generation["model"] == live["producer"] == "round2"
    passed = 0
    for case in live["results"]:
        if case["status"] != "PASS":
            continue
        passed += 1
        identifier = case["tc_id"]
        artifact = directory / "scripts" / f"{identifier}.json"
        check_hash(artifact, saved[identifier]["script_sha256"])
        assert case["script_sha256"] == saved[identifier]["script_sha256"]
        receipt, = read_json(directory / "live/evidence" / identifier / "receipts.json")
        assert receipt["action"] == read_json(artifact)["command"]
        assert receipt["dispatch"] == "RETURNED" and receipt["expected_state_verified"]
        for phase in ("before", "after"):
            screen = case[phase]
            assert screen == receipt[phase]
            check_hash(directory / "live" / screen["image"], screen["image_sha256"])
            check_hash(directory / "live" / screen["hierarchy"], screen["hierarchy_sha256"])
            model_id = f"{identifier}:fresh-{phase}"
            assert reports["round2"][model_id]["gold"] == ("TRUE" if phase == "after" else "FALSE")
    summary = read_json(directory / "summary.json")
    assert passed == summary["appium_passed"] and len(saved) == summary["scripts_saved"]
    return passed, live["fixed_test_count"]


def verify_training_artifacts():
    for name, dataset in (("round2", "splits/execute-round2"), ("round3", "bilingual/fit")):
        root = RESULTS / "training" / name
        manifest = read_json(root / "manifest.json")
        for filename, digest in manifest["data_sha256"].items():
            path = DATASETS / "splits" / filename if filename.startswith("androidworld/") else DATASETS / dataset / filename
            check_hash(path,digest)
        stats = read_json(root / "summary.json")
        validation = {step["step"] for step in stats["trajectory"]}
        assert stats["selected_trained_step"] in validation


def verify_bilingual():
    root=DATASETS/"bilingual/paired-test"
    entries=verify_reports(root,RESULTS/"bilingual",{key:f"{key}.json" for key in ("qwen","imajev","round2","round3")})
    summary=read_json(RESULTS/"bilingual/comparison.json")
    for arm,rows in entries.items():
        for language in ("ko","en"):
            execute=[r for key,r in rows.items() if key.endswith("-"+language) and r["task"]=="expected_verification"]
            known={"correct":sum(r["correct"] for r in execute),"total":len(execute)}
            assert known==summary["models"][arm][language]["execute"]
    return len(entries["round3"])


def verify_full_corpus():
    root=DATASETS/"full-corpus"
    out=RESULTS/"full-corpus"
    manifest=read_json(root/"corpus-manifest.json")
    db=root/"tc_catalog.sqlite3"
    check_hash(db,manifest["db_sha256"])
    with sqlite3.connect(f"{db.as_uri()}?mode=ro",uri=True) as sql:
        assert sql.execute("select count(*) from originals").fetchone()[0]==manifest["original_rows"]
        for table in ("generation","execution"):
            assert sql.execute(f"select count(*) from {table}").fetchone()[0]==manifest["coverage"][table]
            assert not sql.execute(f"select 1 from {table} join originals on {table}.rowid=originals.rowid where disposition<>'reference' limit 1").fetchone()
    verify_reports(root/"direct-panel",out/"scores",
                   {arm:arm+".json" for arm in ("qwen-direct","round3-direct")},
                   {"qwen-direct":"qwen","round3-direct":"round3"})
    verify_reports(root/"corpus-panel",out/"scores",{"round3-catalog":"round3-catalog.json"},
                   {"round3-catalog":"round3"})
    replay=verify_replay(out/"generation",out/"replay")
    assert replay==read_json(out/"scores/comparison.json")["generated_replay"]
    for case in read_json(out/"replay/summary.json")["results"]:
        if case["status"]!="PASS":
            continue
        tc=case["tc_id"]
        script=read_json(out/"generation"/f"{tc}.json")
        app=case["before"]["image"].split("/",1)[0]
        receipt,=read_json(out/"replay"/app/tc/"receipts.json")
        assert receipt["action"]==script["action"]
        assert receipt["dispatch"]=="RETURNED" and receipt["expected_state_verified"]
        for phase in ("before","after"):
            for artifact in ("image","hierarchy"):
                assert case[phase][artifact]==app+"/"+receipt[phase][artifact]
                assert case[phase][artifact+"_sha256"]==receipt[phase][artifact+"_sha256"]
    return manifest["original_rows"],replay


def main():
    verify_training_artifacts()
    rows = verify_new_apps()
    passed, count = verify_appium()
    bilingual = verify_bilingual()
    originals,replay = verify_full_corpus()
    print(f"Verified {rows} screen rows, {bilingual} bilingual rows, {originals:,} catalog rows, "
          f"and Appium artifacts for {passed}/{count} and "
          f"{replay['passes_with_matching_saved_command_and_evidence']}/{replay['saved']} emulator runs.")


if __name__ == "__main__":
    main()
