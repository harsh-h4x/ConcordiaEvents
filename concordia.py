"""ConcordiaEvents: read-only review of synthetic event exports."""
from __future__ import annotations
import json
import re
import datetime as dt
from html import escape
from pathlib import Path

SOURCES = frozenset({"praetor-cloud", "argus-intelligence", "aegis-ledger"})
SEVERITIES = ("info","low","medium","high")
FIELDS = {"schema_version","source","event_id","observed_at","event_type","severity","summary","evidence_refs"}
TOKEN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,95}$")
UTC_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$")
EVENT_TYPE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,95}$")
PRAETOR_FIELDS = {"schema_version","previous_sha256","current_sha256","observed_at","count","drift","policy_review_count","cost_estimate","findings","events","review_required","report_sha256"}
AEGIS_FIELDS = {"schema_version","fictional","input_sha256","transactions","events","audit"}
MAX_BYTES = 2_000_000
MAX_EVENTS = 1000

class ValidationError(ValueError):
    pass

def _token(value):
    return isinstance(value, str) and TOKEN.fullmatch(value) is not None

def _strict_pairs(pairs):
    result = {}
    for k,v in pairs:
        if k in result:
            raise ValidationError("duplicate JSON key")
        result[k] = v
    return result

def _invalid_constant(_):
    raise ValidationError("invalid JSON constant")

def parse_json(raw: bytes):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:
        raise ValidationError("JSON exceeds byte limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_pairs,
                          parse_constant=_invalid_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValidationError("invalid or unsupported JSON") from exc

def _timestamp(value):
    if not isinstance(value,str) or not UTC_TIME.fullmatch(value):
        raise ValidationError("invalid UTC timestamp")
    try:
        base = value[:-1] if value.endswith("Z") else value[:-6]
        seconds, separator, fraction = base.partition(".")
        normalized = seconds + "." + fraction.ljust(6,"0") + "+00:00"
        return dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValidationError("invalid UTC timestamp") from exc

def validate_event(event):
    if not isinstance(event,dict) or set(event)!=FIELDS:
        raise ValidationError("unexpected event fields")
    if event["schema_version"]!="1" or not isinstance(event["source"],str) or event["source"] not in SOURCES:
        raise ValidationError("unsupported schema version or source")
    if not _token(event["event_id"]) or not isinstance(event["event_type"],str) or EVENT_TYPE.fullmatch(event["event_type"]) is None:
        raise ValidationError("invalid event identifier or type")
    ts = _timestamp(event["observed_at"])
    if not isinstance(event["severity"],str) or event["severity"] not in SEVERITIES:
        raise ValidationError("invalid severity")
    summary = event["summary"]
    if not isinstance(summary,str) or not 1<=len(summary)<=240 or any(ord(c)<32 or ord(c)>126 for c in summary):
        raise ValidationError("summary must contain 1-240 printable ASCII characters")
    refs = event["evidence_refs"]
    if not isinstance(refs,list) or len(refs)>16 or not all(_token(r) for r in refs) or len(set(refs))!=len(refs):
        raise ValidationError("invalid evidence references")
    return {**event,"observed_at":ts.isoformat(timespec="microseconds").replace("+00:00","Z"),
            "evidence_refs":sorted(refs)}

def extract_events(document):
    """Accept only known reviewed JSON envelope shapes; ignore non-event fields."""
    if isinstance(document,list):
        return document
    if not isinstance(document,dict) or document.get("schema_version")!="1":
        raise ValidationError("unsupported document envelope")
    if set(document)==PRAETOR_FIELDS:
        source="praetor-cloud"
    elif set(document)==AEGIS_FIELDS and document.get("fictional") is True:
        source="aegis-ledger"
    else:
        raise ValidationError("unsupported document envelope")
    events=document["events"]
    if not isinstance(events,list) or not all(isinstance(x,dict) and x.get("source")==source for x in events):
        raise ValidationError("invalid envelope event source")
    return events

def review_events(documents):
    """Validate, normalize, deduplicate, then sort explicit pre-supplied documents."""
    if not isinstance(documents,list) or not 1<=len(documents)<=16:
        raise ValidationError("expected 1-16 event arrays")
    count=0
    index={}
    for document in documents:
        document=extract_events(document)
        count+=len(document)
        if count>MAX_EVENTS:
            raise ValidationError("event limit exceeded")
        for raw in document:
            event=validate_event(raw)
            key=(event["source"],event["event_id"])
            if key in index and index[key]!=event:
                raise ValidationError("conflicting event identity")
            index[key]=event
    return sorted(index.values(),key=lambda e:(e["observed_at"],e["source"],e["event_id"]))

def report(events,cases=None):
    """Build reviewer-directed case groups; never infer relations."""
    events=review_events([events])
    cases=[] if cases is None else cases
    if not isinstance(cases,list) or len(cases)>100:
        raise ValidationError("invalid case array")
    index={(e["source"],e["event_id"]):e for e in events}
    case_ids=set()
    groups=[]
    assigned=set()
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"case_id","members"} or not _token(case["case_id"]) or case["case_id"] in case_ids:
            raise ValidationError("invalid or duplicate case")
        case_ids.add(case["case_id"])
        members=case["members"]
        if not isinstance(members,list) or not 1<=len(members)<=100:
            raise ValidationError("invalid case members")
        resolved=set()
        for member in members:
            if not isinstance(member,dict) or set(member)!={"source","event_id"} or not _token(member["source"]) or not _token(member["event_id"]):
                raise ValidationError("invalid member")
            key=(member["source"],member["event_id"])
            if key not in index or key in resolved or key in assigned:
                raise ValidationError("unknown or duplicate member")
            resolved.add(key)
            assigned.add(key)
        groups.append({"case_id":case["case_id"],"events":[e for e in events if (e["source"],e["event_id"]) in resolved]})
    return {"schema_version":"1","total_events":len(events),
            "by_source":{s:sum(e["source"]==s for e in events) for s in sorted(SOURCES)},
            "by_severity":{s:sum(e["severity"]==s for e in events) for s in SEVERITIES},
            "events":events, "cases":sorted(groups,key=lambda c:c["case_id"]),
            "ungrouped_count":len(events)-len(assigned)}

def render_html(result):
    """Static escaped local dashboard, no JS or external assets."""
    def e(s):return escape(str(s))
    counts="".join(f"<li>{e(k)}: {e(v)}</li>" for k,v in result["by_source"].items())
    sev="".join(f"<li>{e(k)}: {e(v)}</li>" for k,v in result["by_severity"].items())
    rows="".join("<tr>"+"".join("<td>"+e(x)+"</td>" for x in
       [v["observed_at"],v["source"],v["event_id"],v["severity"],v["event_type"],v["summary"],", ".join(v["evidence_refs"])])+"</tr>" for v in result["events"])
    cases="".join(f"<li>{e(c['case_id'])}: {len(c['events'])} events</li>" for c in result["cases"])
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>ConcordiaEvents review</title>'
      '<meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font:16px system-ui;margin:2rem;line-height:1.5;color:#18354b}'
      'main{max-width:1100px;margin:auto}table{border-collapse:collapse;width:100%}td,th{padding:.65rem;border:1px solid #cbd5e1;text-align:left}'
      'th{background:#eff6ff}section{overflow:auto}</style><main><h1>ConcordiaEvents</h1>'
      '<p>Synthetic local review; groups are reviewer-supplied, not inferred. Do not include secrets or personal data.</p>'
      f'<h2>Summary: {e(result["total_events"])} events</h2><h3>Sources</h3><ul>{counts}</ul><h3>Severity</h3><ul>{sev}</ul>'
      f'<h2>Cases</h2><ul>{cases}</ul><p>Ungrouped: {e(result["ungrouped_count"])}</p>'
      '<h2>Timeline</h2><section><table><thead><tr><th>Observed UTC</th><th>Source</th><th>ID</th><th>Severity</th><th>Type</th><th>Summary</th><th>Evidence references</th></tr></thead>'
      f'<tbody>{rows}</tbody></table></section></main></html>')

def load_file(path):
    with Path(path).open("rb") as stream:
        return parse_json(stream.read(MAX_BYTES+1))

def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description="Offline synthetic event reviewer")
    parser.add_argument("inputs",nargs="+")
    parser.add_argument("--cases",help="explicit reviewer case membership JSON")
    parser.add_argument("--format",choices=["json","html"],default="json")
    args=parser.parse_args(argv)
    try:
        if len(args.inputs)>16: raise ValidationError("input limit exceeded")
        result=report(review_events([load_file(p) for p in args.inputs]),load_file(args.cases) if args.cases else None)
        print(json.dumps(result,indent=2,ensure_ascii=True) if args.format=="json" else render_html(result))
    except (ValidationError,OSError):
        parser.exit(2,"ConcordiaEvents: invalid or unreadable local input\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
