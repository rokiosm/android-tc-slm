"""Turn retrieved design evidence into structured, reviewable test cases."""
from dataclasses import asdict, replace
import hashlib
import json
import re
import sqlite3
import subprocess
import sys

from evidence import CODE, clean, collect, retrieve

FIELDS=("TC_ID","depth","Pre Condition","Procedure","Expected Result","TC_Title","App","Feature Group",
        "Evidence","Review Status","Training Ready")


def proposals_from(raw):
    offset=raw.find("[")
    if offset<0:
        return []
    try:
        decoded,_=json.JSONDecoder().raw_decode(raw[offset:])
    except ValueError:
        return []
    return [item for item in decoded if isinstance(item,dict)] if isinstance(decoded,list) else []


def generate_proposals(base, app, focus, facts):
    if base is None or not facts:
        return [], "근거 규칙"
    payload={"app":app,"focus":focus,"evidence":[asdict(row) for row in facts[:12]]}
    try:
        result=subprocess.run([sys.executable,"-B",str(CODE/"model_worker.py"),str(base)],
                              input=json.dumps(payload,ensure_ascii=False),
                              capture_output=True,text=True,timeout=150,check=True)
        proposals=proposals_from(result.stdout)
        if proposals:
            return proposals,"로컬 Qwen"
    except (OSError,subprocess.SubprocessError):
        pass
    return [],"근거 규칙 · 모델 응답을 사용할 수 없음"


def refined(fact, app, title=""):
    if fact.kind=="transition":
        preferred=f"{fact.control} 선택 후 {fact.target} 화면 확인"
        anchors=(fact.control,fact.target)
        step={"action":"tap","target":fact.control}
        assertion={"predicate":"screen_visible","target":fact.target}
        pre=f"{fact.start} 화면이 열려 있다."
        procedure=f"1. {fact.start} 화면에서 [{fact.control}]을 선택한다."
        expected=f"{fact.target} 화면이 표시된다."
        state="절차 확인 가능"
    elif fact.kind=="visible":
        preferred=f"{fact.target} 표시 확인"
        anchors=(fact.target,)
        step={"action":"observe","target":fact.target}
        assertion={"predicate":"visible_text","target":fact.target}
        pre="참고 이미지와 같은 화면을 표시할 수 있다."
        procedure=f"1. 해당 화면을 열고 [{fact.target}] 문구가 보이는지 확인한다."
        expected=f"{fact.target} 문구가 화면에 표시된다."
        state="표시 확인"
    else:
        preferred="설계 설명의 테스트 근거 확인"
        anchors=()
        step=assertion=None
        pre="출발 화면과 필요한 앱 상태를 확인한다."
        procedure="조작 대상과 실행 단계를 설계 자료에서 추가로 확인한다."
        expected="육안 또는 관측값으로 확인할 수 있는 결과 조건이 필요하다."
        state="근거 보완"
    title=clean(title,65)
    title=title if any(name.casefold() in title.casefold() for name in anchors) else preferred
    identity=json.dumps([app,fact.kind,fact.start,fact.control,fact.target,
                         fact.text if fact.kind=="description" else ""],ensure_ascii=False)
    key="TC-"+hashlib.sha256(identity.encode()).hexdigest()[:12].upper()
    return {"id":key,"app":app,"title":title,"status":state,"precondition":pre,"procedure":procedure,
            "expected":expected,"step":step,"assertion":assertion,"evidence":asdict(fact)}


def validate_description(fact, proposal):
    if fact.kind!="description" or fact.start or not proposal:
        return fact
    anchors=tuple(clean(proposal.get(key),120) for key in ("start","control","target"))
    # Only promote an explicit, ordered relationship with source-exact spans.
    previous=0
    for span in anchors:
        if not span:
            return fact
        position=fact.text.find(span,previous)
        if position<0:
            return fact
        previous=position+len(span)
    if len({a.casefold() for a in anchors})!=3 or not re.search(
        r"누르|클릭|선택|열리|이동|표시|(?:tap|click|select)\b.*(?:opens?|shows?|navigat|display)",fact.text,re.I
    ):
        return fact
    return replace(fact,kind="transition",start=anchors[0],control=anchors[1],target=anchors[2])


def new_run(data,payload,base):
    app=clean(payload.get("app"),100)
    focus=clean(payload.get("focus"),200)
    description=payload.get("description","")
    files=payload.get("files",[])
    if not app or not isinstance(description,str) or len(description)>16000 or not isinstance(files,list) or len(files)>5:
        raise ValueError("앱 이름을 입력하세요. 설명은 16,000자, 파일은 5개까지 지원합니다.")
    if not description.strip() and not files:
        raise ValueError("앱 설명 또는 설계 파일을 추가하세요.")
    facts=collect(description,files,data)
    if not facts:
        raise ValueError("근거를 찾지 못했습니다. 읽을 수 있는 문서나 설명을 함께 넣어주세요.")
    retrieved=retrieve(facts,focus)
    proposals,mode=generate_proposals(base,app,focus,retrieved)
    by_id={row.id:row for row in retrieved}
    picked={}
    proposals_by_id={}
    for item in proposals:
        key=item.get("evidence")
        if isinstance(key,str) and key in by_id:
            picked.setdefault(key,clean(item.get("title"),65))
            proposals_by_id.setdefault(key,item)
    ordered=picked | {f.id:"" for f in retrieved if f.id not in picked}
    cases={}
    pending=0
    for key,title in ordered.items():
        fact=validate_description(by_id[key],proposals_by_id.get(key))
        if fact.kind=="description":
            if pending==2:
                continue
            pending+=1
        row=refined(fact,app,title)
        cases.setdefault(row["id"],row)
        if len(cases)==10:
            break
    response={"app":app,"mode":mode,"sources":len({f.source for f in facts}),"evidence":len(facts),
              "proposed":[{"evidence":key,"title":value} for key,value in picked.items()],
              "cases":list(cases.values())}
    serial=json.dumps(response,ensure_ascii=False,sort_keys=True)
    rid=hashlib.sha256(serial.encode()).hexdigest()[:24]
    with sqlite3.connect(data/"workbench.sqlite3") as db:
        db.execute("INSERT OR IGNORE INTO runs VALUES (?,?)",(rid,serial))
    return {"run_id":rid,**response}


def save(data,payload):
    rid=payload.get("run_id")
    selected=payload.get("case_ids")
    if not isinstance(rid,str) or not isinstance(selected,list) or not selected or any(not isinstance(k,str) for k in selected):
        raise ValueError("저장할 TC를 선택하세요.")
    with sqlite3.connect(data/"workbench.sqlite3") as db:
        saved=db.execute("SELECT body FROM runs WHERE id=?",(rid,)).fetchone()
        if not saved:
            raise ValueError("이 초안을 찾을 수 없습니다. 자료를 다시 분석하세요.")
        rows={r["id"]:r for r in json.loads(saved[0])["cases"]}
        if set(selected)-set(rows):
            raise ValueError("알 수 없는 TC가 포함되어 있습니다.")
        for cid in dict.fromkeys(selected):
            db.execute("INSERT INTO cases VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                       (cid,json.dumps(rows[cid],ensure_ascii=False,sort_keys=True)))
    return {"saved":len(set(selected))}


def setup(data):
    data.mkdir(parents=True,exist_ok=True,mode=0o700)
    with sqlite3.connect(data/"workbench.sqlite3") as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, body TEXT NOT NULL);
                         CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, body TEXT NOT NULL);""")


def library(data):
    with sqlite3.connect(data/"workbench.sqlite3") as db:
        return [json.loads(row[0]) for row in db.execute("SELECT body FROM cases ORDER BY rowid DESC")]


def csv_rows(rows):
    for r in rows:
        yield (r["id"],f'{r["app"]} > 설계 검증',r["precondition"],r["procedure"],r["expected"],r["title"],
               r["app"],"설계 검증",f'{r["evidence"]["source"]} · {r["evidence"]["location"]}',r["status"],"false")
