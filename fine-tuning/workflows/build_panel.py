"""Prepare direct and corpus-reference panels from independently replayed native cases."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import random
import re
import shutil
import sqlite3

from lxml import etree

from build_catalog import sha, write, write_jsonl

APPS={"fossify":("Fossify Notes","org.fossify.notes"),
      "antenna":("AntennaPod","de.danoeh.antennapod")}
EXEC_OPTIONS={"TRUE":"현재 화면에서 기대 결과의 필수 조건을 모두 확인했다.",
              "FALSE":"현재 화면에서 기대 결과에 어긋나는 명확한 상태를 확인했다."}
STOP={"버튼","화면","설정","아이콘","메뉴","현재","항목","선택한다","누른다","확인한다","표시된다",
      "경우","보기","실행","항목을","화면에서","누르고","그리고","after","the","for","tap","click","open","that","and"}


def load(path):
    return json.loads(path.read_text())


def read_evidence(folder,frame):
    paths={key:folder/frame[key] for key in ("image","hierarchy")}
    for key,path in paths.items():
        if not path.resolve().is_relative_to(folder.resolve()) or sha(path)!=frame[key+"_sha256"]:
            raise RuntimeError(f"Changed evidence for {path}")
    return paths


def show(node):
    label=" ".join(dict.fromkeys(part for part in (
        node.get("text") if node.get("showing-hint")!="true" else None,
        node.get("content-desc"),node.get("hint"),
    ) if part))[:180]
    rid=(node.get("resource-id") or "").rsplit("/",1)[-1]
    return label or rid.replace("_"," ") or ""


def candidates(root,package,action):
    nodes=[n for n in root.iter() if n.get("package")==package and n.get("enabled")!="false"
           and n.get("displayed")!="false" and n.get("bounds")]
    choice_list={}
    def put(label,rid,kind):
        description=f"{kind} · {label}" + (f" [{rid}]" if rid and rid!=label else "")
        choice_list.setdefault(description,(label,rid))
        return description
    for node in nodes:
        rid=(node.get("resource-id") or "").rsplit("/",1)[-1]
        label=show(node)
        if not label or len(label)>85:
            continue
        widget=node.get("class","")
        if widget.endswith("EditText"):
            put(label,rid,"텍스트 입력")
        if node.get("clickable")=="true" or (
          any(n.get("clickable")=="true" and n.get("enabled")=="true" for n in list(node.iterancestors())[:2])
          and (node.get("text") or node.get("content-desc"))
        ):
            put(label,rid,"누르기")
    back=put("Android 뒤로가기","","탐색")
    if action["action"]=="back":
        return back,choice_list
    selected=[node for node in nodes if all(node.get(k)==v for k,v in action["target"]["where"].items())]
    if len(selected)!=1:
        return None,choice_list
    node=selected[0]
    label=show(node)
    rid=(node.get("resource-id") or "").rsplit("/",1)[-1]
    if action.get("gesture_anchor"):
        markers=[node for node in nodes if all(node.get(k)==v for k,v in action["gesture_anchor"].items())]
        if len(markers)!=1:
            return None,choice_list
        label=f"{show(markers[0])} 행의 체크박스"
    if not label:
        return None,choice_list
    kind="텍스트 입력" if action["action"]=="type" else "누르기"
    return put(label,rid,kind),choice_list


def copy_state(paths,frame,case,which,panels):
    name=f"evidence/{case}-{which}.png"
    for output in panels:
        p=output/name
        p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(paths["image"],p)
        shutil.copyfile(paths["hierarchy"],p.with_suffix(".xml"))
    return {"image":name,"sha256":frame["image_sha256"],"hierarchy_sha256":frame["hierarchy_sha256"]}


def reference(cpu,stage,item,criterions):
    # Query only visible names, original title and procedure. For Execute, keep the goal
    # in the test request and never substitute a catalog expected-result field for native observation.
    text=" ".join([item["TC_Title"],item["Procedure"],*criterions])
    words=[]
    for m in re.findall("[A-Za-z][A-Za-z0-9]+|[가-힣]{2,}",text):
        term=m.casefold()
        if term not in STOP and term not in words:
            words.append(term)
    if not words:
        return None
    query=" OR ".join('"'+t+'"' for t in words[:21])
    table="generation" if stage=="target_binding" else "execution"
    field="t.procedure" if table=="generation" else "t.expected"
    matches=cpu.execute(f"SELECT t.tc_id,{field},t.filename FROM {table} JOIN originals t "
                        f"ON t.rowid={table}.rowid WHERE {table} MATCH ? ORDER BY bm25({table}),t.rowid LIMIT 1",
                        (query,)).fetchall()
    if not matches:
        return None
    i,body,f=matches[0]
    body=re.sub(r"\s+"," ",body).strip()[:165]
    return {"id":i,"source_csv":f,"text":body}


class Panel:
    def __init__(self,output,catalog):
        self.output=output
        self.panels=(output/"direct-panel",output/"corpus-panel")
        self.inputs=[]
        self.refs=[]
        self.gold=[]
        self.index=[]
        self.bindings={}
        self.skips=[]
        self.native=[]
        self.cpu=sqlite3.connect(f"{catalog.resolve().as_uri()}?mode=ro",uri=True)

    def add(self,item,app,case,suffix,task,frame,state,criteria,correct,variant):
        aid=case+":"+suffix
        guidance=("현재 TC 순서에 필요한 조작과 대상을 고른다. 근거가 부족하거나 대상 후보가 없으면 보류한다."
                  if task=="target_binding" else
                  "TC 실행을 가정하지 않는다. 현재 화면의 증거로 기대 결과를 판단하고, 필수 정보가 없으면 보류한다.")
        row={"id":aid,"task":task,"group":app,"image":frame["image"],"sha256":frame["sha256"],"request":{
            "state":state,"questions":{"decision":{"type":"choice","instructions":guidance,"criteria":criteria}}}}
        augmented=deepcopy(row)
        example=reference(self.cpu,task,item,list(criteria.values()) if task=="target_binding" else [])
        if example:
            desc=("다른 TC의 절차 참고 자료다. 현재 화면이나 실행 결과의 근거로 사용하지 않는다."
                  if task=="target_binding" else
                  "다른 TC의 기대 조건 예시다. 현재 관측값이나 실행 성공의 근거로 사용하지 않는다.")
            augmented["request"]["state"]["other_case_reference"]=desc+" "+example["text"]
        self.inputs.append(row)
        self.refs.append(augmented)
        self.gold.append({"id":aid,"expected":correct})
        self.index.append({"id":aid,"tc_id":case,"source_case_id":case,"lineage_group":app.casefold(),"app":app,
                           "split":"test","variant":variant,"image_sha256":frame["sha256"],
                           "hierarchy_sha256":frame["hierarchy_sha256"],"catalog_reference_id":example["id"] if example else None,
                           "catalog_reference_source":example["source_csv"] if example else None,
                           **({"screen_support":correct=="TRUE"} if task=="expected_verification" else {})})

    def case(self,folder,key,item,position):
        app,pkg=APPS[key]
        case=item["TC_ID"]
        if item["status"]!="PASS":
            self.skips.append({"tc_id":case,"app":app,"reason":item.get("error",item["status"])})
            return
        paths_before=read_evidence(folder,item["before"])
        paths_after=read_evidence(folder,item["after"])
        before=copy_state(paths_before,item["before"],case,"before",self.panels)
        after=copy_state(paths_after,item["after"],case,"after",self.panels)
        contract=load(folder/case/"contract.json")
        receipts=load(folder/case/"receipts.json")
        step=next(r for r in receipts if r["phase"]=="case")
        if step["action"]!=contract["action"] or step["dispatch"]!="RETURNED" or not step["expected_state_verified"]:
            raise RuntimeError(f"Missing native action receipt: {case}")
        self.native.append({"tc_id":case,"native_status":"PASS","app":app,"contract_action":step["action"],
                            "before":before,"after":after})
        phrasing={"app":app,"precondition":item["Pre Condition"],"procedure":item["Procedure"]}
        target,offered=candidates(etree.parse(paths_before["hierarchy"]).getroot(),pkg,contract["action"])
        if target and len(offered)>=2:
            options=sorted(offered, key=lambda k:(not bool(set(re.findall("[A-Za-z]{2,}",item["Procedure"].casefold()))&
                                            set(re.findall("[A-Za-z]{2,}",k.casefold()))),k))
            alternatives=[k for k in options if k!=target][:9]
            chosen=[target,*alternatives]
            random.Random(case).shuffle(chosen)
            criteria={f"C{i:03}":k for i,k in enumerate(chosen,1)}
            gold=next(k for k,v in criteria.items() if v==target)
            self.add(item,app,case,"gen", "target_binding",before,phrasing,criteria,gold,"visible-target")
            self.bindings[case]={"allowed_choice":gold,"action":contract["action"],
                                 "frame_sha256":before["sha256"],"contract_sha256":sha(folder/case/"contract.json"),"app_key":key}
            if position%4==0 and len(alternatives)>=2:
                reduced={k:v for k,v in criteria.items() if k!=gold}
                self.add(item,app,case,"gen-missing","target_binding",before,phrasing,reduced,"UNKNOWN","removed-target")
        else:
            self.skips.append({"tc_id":case,"app":app,"reason":"Generation target or distractor was not independently observable"})
        execution={**phrasing,"expected_result":item["Expected Result"]}
        self.add(item,app,case,"exec-before","expected_verification",before,execution,EXEC_OPTIONS,"FALSE","before")
        self.add(item,app,case,"exec-after","expected_verification",after,execution,EXEC_OPTIONS,"TRUE","after")

    def finalize(self):
        common={"panel_rows":len(self.inputs),"confidence_threshold":.60,"predeclared_reference_limit":1,
                "holdout_note":"All replay app families and previously assigned validation/test groups are excluded from retrieval fitting."}
        for root,rows in zip(self.panels,(self.inputs,self.refs),strict=True):
            root.mkdir(parents=True,exist_ok=True)
            for name,content in (("panel",rows),("labels",self.gold),("index",self.index)):
                write_jsonl(root/f"{name}.jsonl",content)
            write(root/"manifest.json",{**common,**{name+"_sha256":sha(root/f"{name}.jsonl") for name in ("panel","labels","index")}})
        write(self.output/"native-audit.json",{"runs":self.native,"unscored":self.skips})
        write(self.output/"allowed-bindings.json",self.bindings)
        print({"rows":len(self.inputs),"live_tcs":len(self.native),"gen_scored":len(self.bindings),
               "variants":dict(Counter(i["variant"] for i in self.index)),"references":sum(bool(i["catalog_reference_id"]) for i in self.index)},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-evidence",type=Path,required=True)
    parser.add_argument("--catalog",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True)
    panel=Panel(args.output,args.catalog)
    for key in APPS:
        src=args.native_evidence/key
        summary=load(src/"summary.json")
        for position,item in enumerate(summary["results"],1):
            panel.case(src,key,item,position)
    panel.finalize()
