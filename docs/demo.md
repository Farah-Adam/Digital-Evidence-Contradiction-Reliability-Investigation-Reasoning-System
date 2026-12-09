# Demo workflow — DF-001 Suspected Confidential File Exfiltration (synthetic)

All data in `backend/demo_data/DF-001/` is fictional and labelled as synthetic. The case story
and the hand-labelled ground truth are in `ground_truth.json`.

## 1. Start and load

```powershell
docker compose up --build -d
docker compose exec backend python -m app.cli create-user --email ana@example.test --name "Ana Investigator"
docker compose exec backend python -m app.cli create-user --email lead@example.test --name "Case Lead" --role admin
docker compose exec backend python -m app.demo seed --owner-email ana@example.test
```

The seeder uses the normal services, exactly as a user would:
- creates the case;
- uploads the six sources with their declared timing metadata (each one is hashed, stored
  read-only and parsed);
- links the CSV export as derived from the cloud audit log;
- runs the analysis;
- creates three hypotheses with evidence links;
- adds a note;
- runs the analysis again, so R4 sees the hypotheses.

Sign in at http://localhost:5173 as Ana.

## 2. Walkthrough

| Step | Where | What to show |
|---|---|---|
| 1 | Investigations | The dashboard tiles; open the DF-001 case. |
| 2 | Overview | Case contents: 6 evidence items, 23 events, findings, hypotheses. |
| 3 | Evidence | SHA-256 per item; *Verify integrity now*; *Processed with warnings* on `network_proxy.csv` (record NW-03 has no timestamp). Open `endpoint.txt`: declared UTC+01:00, ±30 s clock. Open `browser_history.csv`: timezone and clock not established. |
| 4 | Events | Original and normalized time side by side; browser events show *not established* and a 26-hour window; filter by evidence. Open an event to see the exact source record. |
| 5 | Findings | Run #2 summary and the R1 pair classification (50 pairs). Three **conflicts**: the USB copy EP-02 is recorded before the cloud, proxy and export downloads. Four **indeterminate** candidates: the proxy clock and the browser timezone, labelled "not a contradiction". One **attribute conflict**: session S-1001 shows two accounts. One **dependency warning**. One **R4** "needs evidence" (H3). |
| 6 | Finding detail | Compared records side by side with raw text, intervals, limitations (declared offset, dependent export) and possible explanations. Record a review, e.g. *Explained* with a note. A note is required. |
| 7 | Evidence → reliability | Assess `network_proxy.csv`. *Pre-fill from system observations* gives: integrity *verified*, timestamp quality *uncertain* (one row has no timestamp), and *unknown* for completeness and context. The system cannot know about the 09:15–09:45 gap, which is recorded only in the provenance notes, so the investigator sets completeness to *partial* and gives the reason. Every dimension needs a reason; there is no score. |
| 8 | Hypotheses | H1: 3 supporting items but **2 independent sources**, because the export depends on the cloud log. H2: single source. H3: needs evidence. Edit H1's assessment and status to show the revision history. |
| 9 | Notes | Add an investigator *conclusion*. |
| 10 | Reports | Generate a version, then open it: case details, evidence inventory with hashes, processing, timeline with source record IDs, automated findings separated from investigator review, reliability, dependencies, hypotheses, conclusions, unresolved issues, audit-chain status and disclaimer. Print to PDF from the browser if needed. |
| 11 | Admin | Sign in as the case lead: all cases are visible. `GET /api/audit/verify`, or `docker compose exec backend python -m app.cli verify-audit`. |

## 3. Reproduce the evaluation

```powershell
docker compose exec backend python -m app.evaluation
```

The output is the same as [`evaluation/RESULTS.md`](evaluation/RESULTS.md).
