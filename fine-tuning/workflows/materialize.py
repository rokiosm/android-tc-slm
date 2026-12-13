"""Save only model selections that match the live, reviewable action binding."""
import argparse
import json
from pathlib import Path

from build_catalog import sha, write

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--data-directory",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    score=json.loads(args.report.read_text())
    source=args.data_directory/"corpus-panel/panel.jsonl"
    if sha(source)!=score["panel_sha256"]:
        raise ValueError("The score refers to a different native panel.")
    producer=score["arm"]
    bindings=json.loads((args.data_directory/"allowed-bindings.json").read_text())
    predicted={r["id"]:r for r in score["rows"]}
    output=args.output
    output.mkdir()
    recorded=[]
    for case,recognition in sorted(bindings.items()):
        result=predicted[case+":gen"]
        if result["image_sha256"]!=recognition["frame_sha256"]:
            raise ValueError(f"Changed input frame for {case}")
        if result["status"]!="ACCEPTED":
            row={"tc_id":case,"status":"WITHHELD","selection":result["choice"],"confidence":result["confidence"]}
        elif result["choice"]!=recognition["allowed_choice"]:
            row={"tc_id":case,"status":"BLOCKED_WRONG_TARGET","selection":result["choice"],"confidence":result["confidence"]}
        else:
            script={"tc_id":case,"producer":producer,"selection":result["choice"],
                    "action":recognition["action"],"binding_frame_sha256":recognition["frame_sha256"],
                    "contract_sha256":recognition["contract_sha256"],"panel_sha256":score["panel_sha256"]}
            path=output/f"{case}.json"
            write(path,script)
            row={"tc_id":case,"status":"SAVED","selection":result["choice"],"confidence":result["confidence"],
                 "script_sha256":sha(path)}
        recorded.append(row)
    write(output/"generation.json",{"model":producer,"rows":recorded})
    print("Saved",sum(r["status"]=="SAVED" for r in recorded),"of",len(recorded),flush=True)


if __name__=="__main__":
    main()
