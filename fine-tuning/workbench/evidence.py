"""Read local design evidence and index the parts that can justify a TC."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import base64
import binascii
import json
import math
import re
import subprocess
import tempfile

MAX_FILE = 10 * 1024 * 1024
MAX_ITEMS = 160
CODE = Path(__file__).resolve().parent
SUFFIXES = {".txt", ".md", ".json", ".pdf", ".png", ".jpg", ".jpeg"}


@dataclass(frozen=True)
class Evidence:
    id: str
    source: str
    location: str
    kind: str
    text: str
    start: str = ""
    control: str = ""
    target: str = ""
    operation: str = "tap"


def clean(value, limit=500):
    return " ".join(str(value or "").split())[:limit]


def clip_label(value):
    return clean(value, 160).strip(" []\"'‘’“”")


FLOW = re.compile(r"^(.+?)\s*(?:→|->)\s*(.+?)\s*(?:→|->)\s*(.+)$")
KOREAN = re.compile(
    r"^(.+?)\s*화면에서\s*(.+?)\s*(?:을|를)?\s*(?:누르면|선택하면|클릭하면)\s*(.+?)\s*"
    r"(?:화면(?:이|으로)?\s*)?(?:표시된다|열린다|이동한다|표시됩니다|열립니다|이동합니다)[.!]?$"
)
GENERIC_CONTROL = re.compile(
    r"^(?:group|frame|rectangle|vector|union|icons?|button|component|container|label)(?:[ _-]*\d+)?$", re.I
)
ENGLISH = re.compile(r"^(?:On|In) (?:the )?(.+?) screen,\s*(?:tap|click|select) (.+?) to (?:open|show) (?:the )?(.+?)(?: screen)?[.!]?$", re.I)


def read_descriptions(text, source, location):
    # Split on list lines and sentence boundaries while preserving versions and decimals.
    for index,line in enumerate(re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z가-힣])",text),1):
        line = clean(re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+","",line))
        if not line:
            continue
        match = FLOW.fullmatch(line) or KOREAN.fullmatch(line) or ENGLISH.fullmatch(line)
        if match:
            start, control, end = map(clip_label,match.groups())
            control = re.sub(r"(?i)^tap\s+|\s*(?:누르기|클릭|선택)$","",control).strip()
            yield dict(source=source,location=f"{location}:{index}",kind="transition",text=line,
                       start=start,control=control,target=end)
        else:
            yield dict(source=source,location=f"{location}:{index}",kind="description",text=line)


def figma_facts(payload, source):
    if not isinstance(payload,dict):
        raise ValueError("Figma JSON의 최상위 구조를 확인하세요.")
    flows=payload.get("transitions")
    if isinstance(flows,list):
        for i,edge in enumerate(flows[:MAX_ITEMS],1):
            if not isinstance(edge,dict):
                continue
            start,control,end=[clip_label(edge.get(k)) for k in ("from","control","to")]
            if all((start,control,end)):
                yield dict(source=source,location=f"transition {i}",kind="transition",
                           text=f"{start} → {control} → {end}",start=start,control=control,target=end)
        return
    annotations=payload.get("annotations")
    if isinstance(annotations,list) and payload.get("page_name"):
        start=clip_label(payload["page_name"])
        for i,item in enumerate(annotations[:MAX_ITEMS],1):
            if not isinstance(item,dict) or item.get("type")!="navigate" or item.get("interactable") is not True:
                continue
            node,dest=item.get("node"),item.get("navigateTo")
            if not isinstance(node,dict) or not isinstance(dest,dict):
                continue
            control,end=[clip_label(obj.get("name")) for obj in (node,dest)]
            if not control or not end or end==start or GENERIC_CONTROL.fullmatch(control):
                continue
            yield dict(source=source,location=f"Figma 주석 {clean(item.get('id') or i,32)}",
                       kind="transition",text=f"{start} → {control} → {end}",start=start,control=control,target=end)
        return
    # Native File API JSON, or the response from selected nodes exported locally.
    nodes = [payload.get("document") or payload]
    if isinstance(payload.get("nodes"),dict):
        nodes = [r.get("document") for r in payload["nodes"].values() if isinstance(r,dict)]
    by_id, edges, frames = {}, [], []
    stack=[(node,"") for node in reversed(nodes) if isinstance(node,dict)]
    while stack and len(by_id)<12000:
        node,frame=stack.pop()
        identifier=clean(node.get("id"),120)
        name=clip_label(node.get("name"))
        if identifier:
            by_id[identifier]=name
        if node.get("type") in {"FRAME","COMPONENT"} and not frame:
            frame=name
            if frame:
                frames.append((identifier,frame))
        reactions=node.get("reactions") or node.get("interactions") or []
        if frame and name and isinstance(reactions,list):
            for item in reactions:
                if not isinstance(item,dict):
                    continue
                trigger=item.get("trigger") or {}
                if not isinstance(trigger,dict) or trigger.get("type","ON_CLICK") not in {"ON_CLICK","ON_TAP"}:
                    continue
                actions=item.get("actions") or [item.get("action")]
                if not isinstance(actions,list):
                    continue
                for action in actions:
                    if isinstance(action,dict) and action.get("destinationId") and action.get("navigation","NAVIGATE") in {"NAVIGATE","SWAP","OVERLAY"}:
                        edges.append((identifier,frame,name,clean(action["destinationId"],120)))
        if frame and name and node.get("transitionNodeID"):
            edges.append((identifier,frame,name,clean(node["transitionNodeID"],120)))
        children=node.get("children")
        if isinstance(children,list):
            stack.extend((child,frame) for child in reversed(children) if isinstance(child,dict))
    for identifier,frame,control,dest in edges:
        target=by_id.get(dest)
        if target:
            yield dict(source=source,location=f"Figma {identifier}",kind="transition",
                       text=f"{frame} → {control} → {target}",start=frame,control=control,target=target)
    for identifier,title in frames:
        yield dict(source=source,location=f"Figma {identifier}",kind="description",text=f"프레임 이름 {title}")


def native_extract(path, cache):
    program=cache/"extract"
    source=CODE/"extract.swift"
    # Compile once locally. This helper understands PDFs and image OCR.
    if not program.exists() or program.stat().st_mtime < source.stat().st_mtime:
        built=cache/"extract.next"
        subprocess.run(["swiftc",str(source),"-o",str(built)],check=True,capture_output=True,timeout=75)
        built.replace(program)
    out = subprocess.run([str(program),str(path)],check=True,capture_output=True,timeout=40)
    return json.loads(out.stdout)


def file_facts(item, cache):
    if not isinstance(item,dict):
        raise ValueError("첨부 파일 형식이 올바르지 않습니다.")
    name=clean(Path(str(item.get("name",""))).name,140)
    suffix=Path(name).suffix.casefold()
    data=item.get("data")
    if suffix not in SUFFIXES or not isinstance(data,str) or len(data)>MAX_FILE * 4 // 3 + 6:
        raise ValueError("지원 파일은 Figma JSON, 사진, PDF, TXT, MD이며 파일당 10 MiB까지 올릴 수 있습니다.")
    try:
        raw=base64.b64decode(data,validate=True)
    except (ValueError,binascii.Error) as error:
        raise ValueError("파일을 읽을 수 없습니다.") from error
    if not raw or len(raw)>MAX_FILE:
        raise ValueError("빈 파일이거나 10 MiB를 초과했습니다.")
    if suffix in {".txt",".md",".json"}:
        value=raw.decode("utf-8-sig")
        yield from (figma_facts(json.loads(value),name) if suffix==".json" else read_descriptions(value,name,"text"))
        return
    try:
        with tempfile.TemporaryDirectory(prefix="tc-evidence-") as temp:
            path=Path(temp)/f"source{suffix}"
            path.write_bytes(raw)
            pages=native_extract(path,cache)
    except (OSError,subprocess.SubprocessError) as error:
        raise ValueError(f"{name}의 PDF·OCR 추출에 실패했습니다. 이 Mac의 Swift 도구 또는 파일을 확인하세요.") from error
    for page in pages:
        if page["kind"]=="text":
            yield from read_descriptions(page["text"],name,page["location"])
        else:
            labels=[clean(s,100) for s in page["text"].splitlines() if len(clean(s))>=2]
            for i,label in enumerate(dict.fromkeys(labels[:28]),1):
                yield dict(source=name,location=f"{page['location']}:{i}",kind="visible",text=label,target=label)


def collect(description, files, cache):
    source=list(read_descriptions(description,"입력한 앱 설명","설명"))[:MAX_ITEMS]
    for file in files:
        facts=list(file_facts(file,cache))[:MAX_ITEMS]
        source.extend(facts)
    unique=[]
    seen=set()
    for fact in source:
        signature=tuple(fact.get(k) for k in ("source","kind","text","start","control","target"))
        if signature not in seen:
            seen.add(signature)
            unique.append(fact)
    destinations=defaultdict(set)
    for row in unique:
        if row["kind"]=="transition":
            destinations[(row["start"].casefold(),row["control"].casefold())].add(row["target"].casefold())
    for row in unique:
        if row["kind"]=="transition":
            pair=(row["start"].casefold(),row["control"].casefold())
            if GENERIC_CONTROL.fullmatch(row["control"]) or len(destinations[pair])>1:
                row["kind"]="description"
    return [Evidence(f"E{i:03}",**row) for i,row in enumerate(unique[:MAX_ITEMS],1)]


def retrieve(facts, query, size=18):
    tokenize=lambda s: re.findall(r"[\w가-힣]{2,}",s.casefold())
    q=Counter(tokenize(query))
    counts=[Counter(tokenize(row.text)) for row in facts]
    document_frequency=Counter(term for doc in counts for term in doc if term in q)
    def score(index):
        row,doc=facts[index],counts[index]
        exact=any(term in row.text.casefold() for term in q)
        value=sum(q[term]*math.log1p(len(facts)/(1+document_frequency[term])) for term in q if term in doc)
        return (int(exact),value,{"transition":2,"visible":1,"description":0}[row.kind])
    ranked=sorted(range(len(facts)),key=score,reverse=True)
    return [facts[i] for i in ranked[:size]]
