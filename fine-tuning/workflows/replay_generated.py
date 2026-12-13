"""Re-run saved generated commands. Reference steps advance fixtures after held cases."""
from collections import Counter
from copy import deepcopy
import argparse
import fcntl
import json
from pathlib import Path
import sys

from build_catalog import sha, write

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tuning-root",type=Path,required=True)
    parser.add_argument("--generated",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--reset-test-fixtures",action="store_true",help="Reset the pinned test app fixtures in the dedicated AVD")
    args=parser.parse_args()
    tuning=args.tuning_root.resolve()
    reference=tuning/"score/existing-tc-replay-20261213"
    sys.path.insert(0,str(reference))
    sys.path.insert(0,str(tuning/"score"))
    import replay
    import android_csv_lab as lab
    original_sequence=replay.Sequence
    generated_root=args.generated
    replay_root=args.output
    source=json.loads((generated_root/"generation.json").read_text())
    rows={r["tc_id"]:r for r in source["rows"]}
    case_model={}
    case_source={}
    class Guarded(original_sequence):
        def run_step(self,spec,phase):
            if phase!="case":
                return super().run_step(spec,phase)
            case=self.directory.name
            output=rows[case]
            if output["status"]!="SAVED":
                case_source[case]="REFERENCE_TO_ADVANCE_FIXTURE"
                return super().run_step(spec,phase)
            path=generated_root/f"{case}.json"
            command=json.loads(path.read_text())
            if (sha(path)!=output["script_sha256"] or command["producer"]!=source["model"] or command["tc_id"]!=case
                    or command["action"]!=spec["action"] or sha(self.directory/"contract.json")!=command["contract_sha256"]):
                raise replay.ReplayError("GENERATED_COMMAND_CONTRACT_MISMATCH")
            materialized=deepcopy(spec)
            materialized["action"]=command["action"]
            case_source[case]="SAVED_MODEL_TARGET"
            case_model[case]=super().run_step(materialized,phase)
            return case_model[case]

    replay.Sequence=Guarded
    replay_root.mkdir()
    lock=tuning/".local2/runs/existing-tc-regression.lock"
    results=[]
    with lock.open("a") as lease:
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for app in ("fossify","antenna"):
            replay.run_app(lab,tuning,replay_root/app,app,args.reset_test_fixtures)
            part=json.loads((replay_root/app/"summary.json").read_text())
            part["uses_models"]=True
            part["generated_jobs"]={r["TC_ID"]:case_source.get(r["TC_ID"],"NOT_RUN") for r in part["results"]}
            write(replay_root/app/"summary.json",part)
            for item in part["results"]:
                case=item["TC_ID"]
                generated=rows[case]
                method=case_source.get(case)
                record={"tc_id":case,"generation_status":generated["status"],"fixture_status":item["status"],
                        "fixture_route":method,"status":"WITHHELD" if generated["status"]!="SAVED" else item["status"]}
                if method=="SAVED_MODEL_TARGET" and item["status"]=="PASS":
                    record["script_sha256"]=generated["script_sha256"]
                    for side in ("before","after"):
                        frame=item[side].copy()
                        frame["image"]=app+"/"+frame["image"]
                        frame["hierarchy"]=app+"/"+frame["hierarchy"]
                        record[side]=frame
                results.append(record)
    write(replay_root/"summary.json",{"producer":source["model"],"fixed_test_count":len(rows),"results":results,
                                    "fixture_routes":dict(Counter(r["fixture_route"] for r in results))})
    print("Saved target executions",sum(r["status"]=="PASS" for r in results),"out of",len(rows),flush=True)


if __name__=="__main__":
    main()
