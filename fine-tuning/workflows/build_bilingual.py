"""Freeze aligned Korean/English training, validation, and paired inference inputs."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil

from build_catalog import sha, write, write_jsonl
from language_pairs import ANDROIDWORLD, NATIVE_ENGLISH, TEST_FIELDS, VISUAL_MARKERS

PROJECT = Path(__file__).resolve().parents[2]

EN_EXEC = ("Do not assume the procedure succeeded. Decide whether the available evidence confirms "
           "the expected result. Withhold judgment when required evidence is missing.")
EN_TARGET = ("Select the interaction target required for the current step. Withhold judgment when "
             "evidence is insufficient or the target is missing from the options.")
EN_OPTIONS = {
    "TRUE": "The current evidence establishes the required result.",
    "FALSE": "The current evidence shows a state that conflicts with the required result.",
}


def load(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def options_in_english(req, task):
    for question in req["questions"].values():
        question["instructions"] = EN_TARGET if task == "target_binding" else EN_EXEC
        if task == "expected_verification":
            assert set(question["criteria"]) == set(EN_OPTIONS)
            question["criteria"] = {key:EN_OPTIONS[key] for key in question["criteria"]}


def copy_image(source_root, dest_root, original_row, prefix):
    src = source_root / original_row["image"]
    expected = original_row["sha256"]
    if sha(src) != expected:
        raise ValueError(f"Changed original evidence: {src}")
    name = "evidence/" + prefix + "-" + src.name
    dest = dest_root / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copyfile(src, dest)
    if sha(dest) != expected:
        raise ValueError(f"Changed copied evidence: {dest}")
    return name


def fit_visual(split, data, fit):
    source = data / "execute-round2"
    labels = {r["id"]:r for r in load(source/f"{split}-labels.jsonl")}
    for row in load(source/f"{split}.jsonl"):
        raw = row["request"]
        lineage = row["id"].split(":")[0]
        label, markers = VISUAL_MARKERS[lineage]
        nxt = deepcopy(raw)
        nxt["state"] = {"app":raw["state"]["app"], "precondition":f"The {raw['state']['app']} start screen is open.",
                        "procedure":f"Tap {label}.", "expected_result":"The next screen displays " +
                        " or ".join(markers) + "."}
        options_in_english(nxt,"expected_verification")
        image = copy_image(source,fit,row,split)
        for language, request in (("ko",raw),("en",nxt)):
            yield {"id":row["id"]+"-"+language, "source_case_id":lineage, "original_id":row["id"],
                   "group":row["group"], "source":labels[row["id"]]["evidence"], "language":language,
                   "gold":labels[row["id"]]["expected"], "image":image,"sha256":row["sha256"],"request":request}


def fit_androidworld(data):
    source = data/"androidworld"
    labels = {r["id"]:r["gold"] for r in load(source/"train-labels.jsonl")}
    for row in load(source/"train-inputs.jsonl"):
        if row["app"]=="Files":
            continue
        lineage = row["tc_id"]
        name = lineage.removeprefix("AW-KO-")
        pre,mode,expected,observed = ANDROIDWORLD[name]
        raw = row["request"]
        nxt = deepcopy(raw)
        observation = int(row["id"].rsplit("-",1)[1])
        nxt["state"] = dict(zip(("app","precondition","procedure","expected_result","observed_state"),
                                (row["app"],pre,mode,expected,observed[observation-1]),strict=True))
        options_in_english(nxt,"expected_verification")
        for language, request in (("ko",raw),("en",nxt)):
            yield {"id":row["id"]+"-"+language,"original_id":row["id"],"source_case_id":lineage,
                   "group":row["app"],"source":"androidworld_synthetic_text","language":language,
                   "gold":labels[row["id"]],"image":None,"request":request}


def fit_native_en(english_source):
    inputs = {r["id"]:r for r in load(english_source/"train-inputs.jsonl")}
    heldout = {r["tc_id"] for name in ("validation", "test") for r in load(english_source/f"{name}-inputs.jsonl")}
    episodes = {r["episode"] for name in ("validation", "test") for r in load(english_source/f"{name}-inputs.jsonl")}
    for row_id,(expected,negative,positive,unobserved) in NATIVE_ENGLISH.items():
        src = inputs[row_id]
        assert src["variant"]=="grounded" and src["split"]=="train"
        assert src["tc_id"] not in heldout and src["episode"] not in episodes
        for observation, gold in ((negative,"FALSE"),(positive,"TRUE"),(unobserved,"UNKNOWN")):
            if observation == expected:
                raise ValueError(f"Identical observation and expectation in {row_id}")
            apps = src["request"]["state"]["apps"]
            req = {"state":{"app":", ".join(apps),"precondition":src["request"]["state"]["current_screen"],
                            "procedure":src["request"]["state"]["procedure"],"expected_result":expected,
                            "observed_state":observation},
                   "questions":{"decision":{"type":"choice","instructions":EN_EXEC,"criteria":EN_OPTIONS.copy()}}}
            yield {"id":row_id+"-"+gold, "original_id":row_id, "source_case_id":src["tc_id"],
                   "group":" / ".join(apps),"source":"guiodyssey_train_caption_adapted","language":"en",
                   "gold":gold,"image":None,"source_url":src["source_url"],"episode":src["episode"],"request":req}


def test_panel(test_source, panel):
    truth = {row["id"]:row["expected"] for row in load(test_source/"labels.jsonl")}
    metadata = {r["id"]:r for r in load(test_source/"index.jsonl")}
    rows,labels,index = [],[],[]
    for row in load(test_source/"panel.jsonl"):
        raw = row["request"]
        en = deepcopy(raw)
        en["state"] = {key:TEST_FIELDS.get(value,value) for key,value in raw["state"].items()}
        for key,value in en["state"].items():
            if key!="app" and value==raw["state"][key]:
                raise ValueError(f"Missing translation of {row['id']} {key}")
        options_in_english(en,row["task"])
        image = copy_image(test_source,panel,row,"paired")
        for language,request in (("ko",raw),("en",en)):
            aid = row["id"]+"-"+language
            meta = metadata[row["id"]]
            lineage = meta["source_case_id"]
            rows.append({**row,"id":aid,"image":image,"request":request})
            labels.append({"id":aid,"expected":truth[row["id"]]})
            index.append({**meta,"id":aid,"original_id":row["id"],"language":language,
                          "comparison_scope":"seen_app_regression" if lineage=="AW-KO-SystemBrightnessMax" else "new_round3_fit_app"})
    for name, records in (("panel",rows),("labels",labels),("index",index)):
        write_jsonl(panel/f"{name}.jsonl",records)
    write(panel/"manifest.json",{"panel_rows":len(rows),"confidence_threshold":.60,
                                **{f"{name}_sha256":sha(panel/f"{name}.jsonl") for name in ("panel","labels","index")}})
    return index


def assert_separation(train, val, test):
    for key in ("source_case_id","original_id","sha256"):
        a = {r.get(key) for r in train} - {None}
        b = {r.get(key) for r in val} - {None}
        c = {r.get("image_sha256" if key=="sha256" else key) for r in test} - {None}
        if a & b or b & c or a & c:
            raise ValueError(f"Overlap across train/validation/test in {key}")
    assert {r["group"] for r in train}.isdisjoint(r["group"] for r in val)
    for rows in (train,val):
        assert len(rows)==len({r["id"] for r in rows})


def summary(rows):
    return {"rows":len(rows),"unique_source_cases":len({r["source_case_id"] for r in rows}),
            "by_language":dict(Counter(r["language"] for r in rows)),
            "by_source":dict(Counter(r["source"] for r in rows)),
            "by_gold":dict(Counter(r["gold"] for r in rows))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tuning-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    tuning=args.tuning_root.resolve()
    args.output.mkdir(parents=True)
    fit, panel = args.output/"fit", args.output/"paired-test"
    data=PROJECT/"datasets/splits"
    test_source=tuning/"score/testclaw-m-followup-20261213/panel"
    english_source=tuning/"score/android-test-expansion-20261213/data"
    train = list(fit_visual("train",data,fit)) + list(fit_androidworld(data)) + list(fit_native_en(english_source))
    val = list(fit_visual("validation",data,fit))
    test = test_panel(test_source,panel)
    assert_separation(train,val,test)
    write_jsonl(fit/"train.jsonl",train)
    write_jsonl(fit/"validation.jsonl",val)
    originals = [data/"execute-round2"/f"{split}{tail}.jsonl" for split in ("train","validation") for tail in ("","-labels")]
    originals += [data/"androidworld"/f"train-{suffix}.jsonl" for suffix in ("inputs","labels")]
    originals += [english_source/"train-inputs.jsonl", test_source/"panel.jsonl", test_source/"labels.jsonl"]
    provenance = {"train":summary(train),"validation":summary(val),
                  "test":{"rows":len(test),"unique_source_cases":len({r["source_case_id"] for r in test}),
                          "by_language":dict(Counter(r["language"] for r in test)),
                          "scope":dict(Counter(r["comparison_scope"] for r in test))},
                  "split_findings":{"shared_case_ids":0,"shared_original_ids":0,"shared_image_hashes":0,
                                    "test_app_notes":"Android Settings also occurs in Train. Test brightness is a seen-app regression."},
                  "upstream_sha256":{str(path.relative_to(PROJECT) if path.is_relative_to(PROJECT) else path.relative_to(tuning)):sha(path) for path in originals}}
    write(args.output/"manifest.json",provenance)
    print({k:provenance[k] for k in ("train","validation","test")},flush=True)


if __name__=="__main__":
    main()
