import unittest
import json
from pathlib import Path
from concordia import ValidationError, validate_event, review_events, report, render_html, parse_json, PRAETOR_FIELDS, AEGIS_FIELDS
PRODUCER_DOCS=[parse_json((Path(__file__).parent/'fixtures'/name).read_bytes()) for name in ('praetor-report.json','argus-events.json','aegis-reviewed.json')]
import unittest,json
class Test(unittest.TestCase):
 def setup_event(self,**extra):
  e={"schema_version":"1","source":"praetor-cloud","event_id":"event-1","observed_at":"2026-12-27T03:00:00Z","event_type":"config-reviewed","severity":"low","summary":"Synthetic approved review","evidence_refs":["ref-a"]}
  e.update(extra);return e
 def test_clean(self): self.assertEqual(review_events([[self.setup_event()]])[0]["observed_at"],"2026-12-27T03:00:00.000000Z")
 def test_duplicate(self): self.assertEqual(len(review_events([[self.setup_event()],[self.setup_event(observed_at="2026-12-27T03:00:00.0Z")]])),1)
 def test_conflict(self):
  with self.assertRaises(ValidationError):review_events([[self.setup_event(),self.setup_event(summary="different")]])
 def test_invalid_time(self):
  for v in ["2026-12-27T03:00:00+01:00","2026-02-30T03:00:00Z","2026-12-27T99:00:00Z",None]:
   with self.assertRaises(ValidationError):validate_event(self.setup_event(observed_at=v))
 def test_invalid_source(self):
  with self.assertRaises(ValidationError):validate_event(self.setup_event(source=[]))
 def test_invalid_severity(self):
  with self.assertRaises(ValidationError):validate_event(self.setup_event(severity={}))
 def test_extra_field(self):
  with self.assertRaises(ValidationError):validate_event(self.setup_event(extra="unexpected"))
 def test_refs(self):
  for v in [["a","a"],["http://foo"],["id with space"],{},[None]]:
   with self.assertRaises(ValidationError):validate_event(self.setup_event(evidence_refs=v))
 def test_summary(self):
  for v in ["","a"*241,"line\nfeed","\u2603",[]]:
   with self.assertRaises(ValidationError):validate_event(self.setup_event(summary=v))
 def test_case(self):
  event=self.setup_event()
  r=report([event],[{"case_id":"case-1","members":[{"source":"praetor-cloud","event_id":"event-1"}]}])
  self.assertEqual(r["ungrouped_count"],0);self.assertEqual(r["cases"][0]["events"][0]["event_id"],"event-1")
 def test_missing(self):
  with self.assertRaises(ValidationError):report([self.setup_event()],[{"case_id":"case-1","members":[{"source":"praetor-cloud","event_id":"missing"}]}])
 def test_html(self):
  h=render_html(report([self.setup_event(summary="<script>")]));self.assertNotIn("<script>",h);self.assertIn("&lt;script&gt;",h)
 def test_parse(self):
  for raw in [b'{"x":1,"x":2}',b'NaN',b'\xff',b'{' , b' '*2000001]:
   with self.assertRaises(ValidationError):parse_json(raw)
 def test_limit(self):
  with self.assertRaises(ValidationError):review_events([[self.setup_event()]*1001])
 def test_sources(self):
  events=[self.setup_event(source="argus-intelligence",event_id="a"),self.setup_event(source="aegis-ledger",event_id="b"),self.setup_event()]
  r=report(events);self.assertEqual(r["total_events"],3);self.assertEqual(list(r["by_source"].values()),[1,1,1]);self.assertEqual(r["ungrouped_count"],3)
 def test_sort(self):
  e=review_events([[self.setup_event(observed_at="2026-12-27T05:00:00Z"),self.setup_event(event_id="a",observed_at="2026-12-27T03:00:00Z")]])
  self.assertEqual(e[0]["event_id"],"a")
 def test_repeat_assignment(self):
  m={"source":"praetor-cloud","event_id":"event-1"}
  with self.assertRaises(ValidationError):report([self.setup_event()],[{"case_id":"a","members":[m]},{"case_id":"b","members":[m]}])
 def test_id(self):
  for v in ["","UPPER","path/a",1,None]:
   with self.assertRaises(ValidationError):validate_event(self.setup_event(event_id=v))
 def test_canonical_offset_and_dotted_type(self):
  e=self.setup_event(event_id="argus-"+"a"*64,evidence_refs=["argus-evidence-"+"b"*64],event_type="fixture.observed",observed_at="2026-12-27T03:00:00+00:00")
  self.assertEqual(validate_event(e)["observed_at"],"2026-12-27T03:00:00.000000Z")
 def test_fraction_lengths(self):
  for digits in ["1","12","123","1234","12345","123456"]:
   e=self.setup_event(observed_at="2026-12-27T03:00:00."+digits+"+00:00")
   self.assertEqual(validate_event(e)["observed_at"],"2026-12-27T03:00:00."+digits.ljust(6,"0")+"Z")
 def test_wrong_envelope_source(self):
  document={k:None for k in PRAETOR_FIELDS};document.update(schema_version="1",events=[self.setup_event(source="argus-intelligence")])
  with self.assertRaises(ValidationError):review_events([document])
 def test_fictional_gate(self):
  document={k:None for k in AEGIS_FIELDS};document.update(schema_version="1",fictional=False,events=[self.setup_event(source="aegis-ledger")])
  with self.assertRaises(ValidationError):review_events([document])
 def test_three_producer_acceptance(self):
  result=report(review_events(PRODUCER_DOCS))
  self.assertEqual(result["total_events"],16)
  self.assertEqual(result["by_source"],{"aegis-ledger":5,"argus-intelligence":1,"praetor-cloud":10})
  self.assertEqual(result["ungrouped_count"],16)
  self.assertEqual(len(review_events(PRODUCER_DOCS+PRODUCER_DOCS)),16)
  self.assertIn("Summary: 16 events",render_html(result))

if __name__=='__main__': unittest.main()
