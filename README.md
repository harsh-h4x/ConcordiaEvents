# ConcordiaEvents

A lightweight, dependency-free local review hub for **pre-supplied synthetic, sanitized** event exports from Praetor Cloud, Argus Intelligence, and Aegis Ledger. It accepts JSON arrays conforming to the shared v1 contract and produces deterministic JSON and an accessible static HTML review dashboard.

## Quick start

Python 3.10+; no network service, API keys, paid dependencies, or runtime installation required.

```bash
python concordia.py examples/praetor-cloud.json examples/argus-intelligence.json examples/aegis-ledger.json --cases examples/cases.json
python concordia.py examples/praetor-cloud.json examples/argus-intelligence.json examples/aegis-ledger.json --cases examples/cases.json --format html > review.html
python -m unittest -v
```

Open review.html locally. The fixture demonstrates **three events, three sources, one reviewer-created case**, and zero ungrouped events. The example inputs are authored synthetic exports, not an independently validated live integration.

## Event contract

Every input is an array of objects with exactly eight fields: schema_version (string "1"), source (praetor-cloud, argus-intelligence, aegis-ledger), event_id (stable, source-scoped opaque token), observed_at (UTC ISO 8601 with Z suffix, precise to at most microseconds), event_type (opaque descriptive token), severity (info, low, medium, high), summary (1-240 printable ASCII characters of sanitized description), evidence_refs (up to 16 unique local opaque reference IDs, **not paths or URLs**). See schema/event-v1.json. Python runtime additionally validates real Gregorian dates, duplicate JSON keys and source-scoped ID conflict, normalizes timestamps and sorts references.

Limits: 2 MB per input, 1-16 event files, at most 1000 input rows, 100 explicit cases, up to 100 members per case. Exact duplicates after normalization collapse; contradictory reuse of an event identity fails closed. Timeline order is by canonical UTC timestamp, source, event ID. Case membership is explicit and exclusive, never inferred from time, identity, or similar summaries.

## Library API

```python
from concordia import review_events, report, render_html
result = report(review_events([cloud_events, intel_events, ledger_events]), cases)
page = render_html(result)
```

Inputs must be supplied by the caller; no automatic collection, external target correlation, probing, outbound network operations, credentials, privileged access or remediation. The contract validates structure, **not truth, source trust, authorization or sanitization**. A human reviewer must remove sensitive or personal details before providing input. Outputs are local and unencrypted; review before sharing. Evidence IDs refer to separate local evidence, not verified evidence content. This is an educational integration prototype, not a production SOC, authoritative audit ledger, or threat intelligence service. No live provider or customer data used.

## License

MIT. See LICENSE.
