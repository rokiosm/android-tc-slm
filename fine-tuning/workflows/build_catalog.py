"""Index the original Android and cross-platform TC catalog with phase-specific reference fields."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

RESERVED_FILES = {"fossify_notes_test_tc_20261213.csv", "android_emulator_new_test_tc_20261213.csv"}
HOLDOUT_APPS = re.compile(r"fossify\s*notes|fossify[-_ ]?notes|antennapod|antenna\s+pod", re.I)
EMPTY = {"", "미기재", "n/a", "none", "-", "not provided"}
HELDOUT_SPLITS = {"validation","val","test","test-local","regression","dev","development","excluded"}
FIELDS = ("precondition","procedure","expected")


def clean(value):
    return (value or "").replace("\x00","").strip()


def canon(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().split())


def fingerprint(fields):
    return hashlib.sha256(json.dumps([canon(value) for value in fields],ensure_ascii=False).encode()).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")


def write_jsonl(path, records):
    path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))


def collect(data):
    csv.field_size_limit(16*1024**2)
    for source in sorted(data.glob("*.csv")):
        with source.open(encoding="utf-8-sig",newline="") as stream:
            reader=csv.DictReader(stream)
            for row in reader:
                key=clean(row.get("TC_ID"))
                if not key:
                    raise ValueError(f"Missing original TC ID in {source.name} around physical line {reader.line_num}")
                pre,how,expected=(clean(row.get(k)) for k in ("Pre Condition","Procedure","Expected Result"))
                raw_ref=clean(row.get("Original TC ID")) or key
                path=clean(row.get("depth"))
                title=clean(row.get("TC_Title"))
                origin=clean(row.get("Source") or row.get("source"))
                app=clean(row.get("App") or row.get("app")) or path.split(">")[0].strip()
                platform=clean(row.get("Platform"))
                lang=clean(row.get("Language")) or ("ko" if re.search("[가-힣]",how) else "en" if how else "")
                split=canon(clean(row.get("Split") or row.get("split")))
                availability=[canon(field) not in EMPTY for field in (pre,how,expected)]
                native=canon(clean(row.get("Device Execution Verified")))=="true"
                quarantine=(source.name in RESERVED_FILES or HOLDOUT_APPS.search(" ".join((app,origin,key,raw_ref,path))) is not None)
                yield {"id":key,"title":title,"original_id":raw_ref,"app":app,"origin":origin,"platform":platform,
                       "language":lang,"split":split,"filename":source.name,"line":reader.line_num,
                       "reference_url":clean(row.get("Source URL") or row.get("evidence_url")),
                       "precondition":pre,"procedure":how,"expected":expected,
                       "has_precondition":availability[0],"has_procedure":availability[1],"has_expected":availability[2],
                       "has_native_flag":native,"native_holdout":quarantine,
                       "signature":fingerprint((pre,how,expected)),
                       "phase_signature":fingerprint((how,expected))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    db = output / "tc_catalog.sqlite3"
    if db.exists():
        raise FileExistsError(db)
    usage=Counter()
    split_counts=Counter()
    seen=defaultdict(set)
    found=list(collect(args.source_directory))
    if not found:
        parser.error('No source TC rows found')
    heldout_signatures={r["phase_signature"] for r in found if r["native_holdout"] and r["has_procedure"] and r["has_expected"]}
    heldout_ids={canon(r[k]) for r in found if r["native_holdout"] for k in ("id","original_id")}
    restricted={r["signature"] for r in found if r["split"] in HELDOUT_SPLITS}
    file_counts=Counter()
    with sqlite3.connect(db) as sql:
        sql.executescript("""
            CREATE TABLE originals(
                tc_id TEXT, original_id TEXT, title TEXT, app TEXT, origin TEXT, platform TEXT, language TEXT,
                split TEXT, filename TEXT, line INTEGER, reference_url TEXT,
                precondition TEXT, procedure TEXT, expected TEXT, signature TEXT, phase_signature TEXT,
                native_flag INTEGER, disposition TEXT);
            CREATE INDEX by_id ON originals(tc_id);
            CREATE INDEX by_signature ON originals(phase_signature);
            CREATE VIRTUAL TABLE generation USING fts5(title, precondition, procedure);
            CREATE VIRTUAL TABLE execution USING fts5(title, procedure, expected);
        """)
        fields=("id","original_id","title","app","origin","platform","language","split","filename","line","reference_url",
                "precondition","procedure","expected","signature","phase_signature","has_native_flag")
        for item in found:
            split_counts[item["split"] or "unassigned"]+=1
            file_counts[item["filename"]]+=1
            same_heldout=(item["native_holdout"] or item["phase_signature"] in heldout_signatures or
                          any(canon(item[k]) in heldout_ids for k in ("id","original_id")))
            previously_reserved=item["split"] in HELDOUT_SPLITS or item["signature"] in restricted
            flag = "reserved_native" if same_heldout else "reserved_prior_split" if previously_reserved else "reference"
            record=sql.execute("INSERT INTO originals VALUES ("+",".join("?" for _ in range(18))+")",
                               [item[k] for k in fields]+[flag])
            usage[flag]+=1
            usage["with_procedure"]+=item["has_procedure"]
            usage["with_procedure_and_expected"]+=item["has_procedure"] and item["has_expected"]
            usage["device_verified_flag"]+=item["has_native_flag"]
            if flag!="reference":
                continue
            for phase,keys,eligible in (
                ("generation",("title","precondition","procedure"),item["has_procedure"]),
                ("execution",("title","procedure","expected"),item["has_procedure"] and item["has_expected"]),
            ):
                exact=item["signature"]
                if eligible and exact not in seen[phase]:
                    sql.execute(
                        f"INSERT INTO {phase}(rowid,{','.join(keys)}) VALUES (?,?,?,?)",
                        [record.lastrowid]+[item[k] for k in keys])
                    seen[phase].add(exact)
                    usage[phase]+=1
        for phase in ("generation","execution"):
            hits=sql.execute(f"SELECT count(*) FROM {phase} JOIN originals ON {phase}.rowid=originals.rowid "
                             "WHERE disposition<>'reference'").fetchone()[0]
            assert hits==0
        assert sql.execute("SELECT count(*) FROM originals").fetchone()[0]==len(found)
        android_reference_counts={
            stage:sql.execute(f"SELECT count(*) FROM {stage} JOIN originals ON originals.rowid={stage}.rowid "
                              "WHERE originals.platform='Android'").fetchone()[0]
            for stage in ("generation","execution")
        }
    manifest={"original_rows":len(found),"csv_files":{name:{"rows":n,"sha256":sha(args.source_directory/name)}
                         for name,n in sorted(file_counts.items())},"coverage":dict(usage),
              "source_split_counts":dict(split_counts),"native_holdout":sorted(RESERVED_FILES),
              "deduplication":"Verbatim normalized precondition, procedure, and expected fields. Originals preserve all source rows.",
              "evidence_contract":"Expected text describes the goal. An Execute label requires separate observed native state.",
              "execution_safety":"CSV fields are searchable text. Only verified Appium fixtures supply executable actions.",
              "db_sha256":sha(db),"platform_counts":dict(Counter(r["platform"] or "미기재" for r in found)),
              "android_reference_counts":android_reference_counts}
    write(output/"corpus-manifest.json",manifest)
    print(manifest["original_rows"],dict(usage),flush=True)


if __name__=="__main__":
    main()
