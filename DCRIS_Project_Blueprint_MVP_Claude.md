# DCRIS --- Digital Evidence Contradiction, Reliability & Investigation Reasoning System

## MVP-First Project Blueprint and Claude Development Guide

**Project type:** Final-year cybersecurity / digital forensics research
and software project\
**Working name:** DCRIS\
**Long title:** Design and Development of a Digital Forensic Evidence
Contradiction Detection and Reliability Assessment System for
Multi-Source Cyber Incident Investigations\
**Build approach:** MVP first. Deliver a small, working, testable
version before expanding.\
**Primary goal:** Help investigators analyze evidence from multiple
sources, identify potential inconsistencies, understand limitations and
dependencies, and document evidence-supported reasoning. The system is
decision-support software; it must not declare a person guilty,
automatically determine malicious intent, or treat a score as proof.

------------------------------------------------------------------------

# 1. Project Overview

DCRIS is a web-based digital forensic investigation and reasoning
platform. It is designed for situations where investigators receive
evidence from different systems and need to understand what the evidence
supports, what appears inconsistent, what is uncertain, and what
additional information may be needed.

The platform is not intended to replace established forensic acquisition
or analysis tools. Its proposed focus is the reasoning layer after
evidence or forensic exports are obtained: normalization, cross-source
comparison, contradiction candidates, source dependencies, un certainty,
hypotheses, review, and traceable reporting.

## Real-world problem

Digital evidence can be: - collected from heterogeneous sources and
represented in different formats; - incomplete or missing; - timestamped
with different time zones or inaccurate device clocks; - duplicated or
derived from the same underlying record; - attributed to an account or
device without proving who operated it; - interpreted differently
depending on context; - contradictory on its face, yet potentially
reconcilable.

Investigators often manually reconcile these issues. A simplistic
correlation system can create false conclusions by treating timestamps
as exact, counting duplicated reports as independent corroboration, or
presenting a suspicious event as proof of intent.

## Proposed solution

DCRIS will: 1. Create and manage investigations. 2. Register evidence
and its provenance. 3. Import a small set of supported evidence formats.
4. Extract and normalize structured observations. 5. Represent timestamp
uncertainty. 6. Compare related observations and flag potential
contradictions. 7. Show relationships and evidence dependencies. 8.
Provide transparent reliability/limitation profiles. 9. Let
investigators create hypotheses and link supporting, contradicting, and
limiting evidence. 10. Generate a traceable investigation report.

## Intended users

-   Digital forensic investigators
-   Incident-response analysts
-   Cybersecurity researchers
-   Corporate investigation teams
-   Forensic students and laboratories

------------------------------------------------------------------------

# 2. MVP Philosophy --- Do Not Build the Whole Vision Now

The full vision is deliberately broad. The initial version must be small
and achievable.

## MVP goal

Demonstrate a complete end-to-end workflow using a controlled sample
investigation:

**Create case → upload evidence → parse data → normalize events → detect
a limited set of conflicts → review findings → create a hypothesis →
export a report.**

Do not implement every forensic format, AI, live acquisition, disk-image
analysis, RAM analysis, mobile forensics, cloud integrations, advanced
graph reasoning, or complex scoring in the first iteration.

## MVP success criteria

The MVP is complete when a user can:

-   sign in to the application;
-   create an investigation;
-   upload CSV, JSON, or TXT evidence files;
-   preserve the original upload and calculate a SHA-256 hash;
-   view evidence metadata and processing status;
-   parse supported structured records into normalized events;
-   see events in a unified table and simple timeline;
-   detect a few explainable contradiction types;
-   open a finding and see exactly which records caused it;
-   mark a finding unresolved, under review, explained, confirmed, or
    dismissed;
-   create a hypothesis and link evidence as supporting or
    contradicting;
-   add investigator notes;
-   generate a basic evidence-linked PDF or HTML report;
-   see an audit history for key actions.

## MVP limitations must be visible in the UI

Clearly label unsupported formats and analysis limitations. The system
must never pretend that a file was fully analyzed if only partial
parsing was performed.

------------------------------------------------------------------------

# 3. Proposed Research Contribution

The candidate research contribution is a transparent forensic reasoning
workflow that combines:

-   context-aware contradiction detection;
-   timestamp interval/uncertainty representation;
-   source and artifact dependency awareness;
-   structured reliability/limitation assessment;
-   evidence-to-hypothesis traceability;
-   human investigator review.

The novelty is **not yet established**. Before finalizing the research
claim, perform a literature review and compare existing open-source and
commercial tools, research papers, and methods. Do not claim "the first
system" or "no existing tool does this" without verified evidence.

## Candidate research gap to investigate

Multi-source forensic evidence may be difficult to reconcile when
artifacts have uncertain time values, incomplete context, duplicated or
derived records, and ambiguous attribution. A transparent system that
identifies potential contradictions while exposing uncertainty and
evidence dependencies may improve investigator review and reduce
overconfident conclusions.

------------------------------------------------------------------------

# 4. MVP Scope

## Included in MVP

### Case management

-   Case ID
-   Title
-   Description
-   Incident type
-   Status
-   Priority
-   Created date
-   Investigator/owner
-   Case notes

### Evidence intake

-   Upload CSV
-   Upload JSON
-   Upload TXT (initially treated as text/notes or supported simple line
    records; avoid pretending arbitrary logs are parsed)
-   Evidence description
-   Evidence source/type
-   Upload timestamp
-   Original filename
-   File size
-   SHA-256 hash
-   Processing status
-   Original evidence preserved separately from derived output

### Parsing

Implement only a small, clearly documented parser set. - CSV with
documented columns - JSON records with documented fields - A simple
supported event schema - TXT only for text preview or a specifically
documented parser

### Normalized event fields

Use a common internal event structure. Initial suggested fields: - event
ID - case ID - evidence ID - source type - event type - timestamp
original - normalized timestamp, when possible - timezone, when known -
uncertainty/precision fields - actor/account - device - source IP -
target/object/file - session identifier - raw record reference - parsed
attributes - normalization warnings

### MVP reasoning engines

1.  **Temporal conflict candidate detection**
    -   Compare time intervals or timestamps with known precision.
    -   Flag only defined incompatible event-order rules.
    -   Do not treat time proximity alone as contradiction.
    -   If uncertainty ranges overlap or clock accuracy is unknown,
        classify ordering as indeterminate rather than assert conflict.
2.  **Simple attribute conflict detection**
    -   Compare claims that explicitly refer to the same entity/event
        and the same field.
    -   Detect incompatible values only where a rule defines them as
        mutually exclusive.
    -   Do not flag different values automatically when context could
        explain them.
3.  **Evidence dependency / duplicate awareness (MVP lightweight)**
    -   Allow an investigator to manually mark records/evidence as
        derived from or duplicated from another source.
    -   Prevent the UI from implying these are independent
        corroborations.
    -   Automated dependency discovery is a future feature.
4.  **Reliability/limitation profile (qualitative, explainable)**
    -   Provenance documented: yes/no/unknown
    -   Integrity checked: verified/not verified/unknown
    -   Completeness: complete/partial/unknown
    -   Timestamp quality: known/uncertain/unknown
    -   Corroboration: independent/possibly dependent/none/unknown
    -   Context sufficiency: sufficient/limited/unknown
    -   Each status needs a reason.
    -   Do not create a pseudo-scientific universal percentage in the
        MVP.
5.  **Human investigator review**
    -   Finding status: unresolved, under investigation, explained,
        confirmed conflict, dismissed, insufficient evidence.
    -   Resolution note required for statuses that close or dismiss a
        finding.
    -   Keep previous status and note history.
6.  **Hypothesis workspace (simple)**
    -   Hypothesis title and description
    -   Supporting evidence links
    -   Contradicting evidence links
    -   Limiting/uncertain evidence links
    -   Alternative explanation text
    -   Investigator assessment text
    -   No automated guilt, intent, or attribution verdict.

## Excluded from MVP

-   Full disk-image parsing
-   RAM/memory dump analysis
-   Live device acquisition
-   Mobile forensic acquisition
-   Automatic malware execution or sandboxing
-   Direct cloud provider integrations
-   Universal artifact support
-   AI-generated conclusions or autonomous investigator
-   Advanced probabilistic reliability scoring
-   Automatic evidence dependency inference
-   Large-scale distributed processing
-   Complex team collaboration
-   Public sharing of evidence
-   Automated attribution of actions to a real person

------------------------------------------------------------------------

# 5. MVP User Flow

## Flow A --- Create investigation

1.  User logs in.
2.  Opens Investigations.
3.  Selects "New Investigation".
4.  Enters title, description, incident type, priority, and scope.
5.  Saves the case.
6.  Opens the case workspace.

## Flow B --- Upload evidence

1.  Investigator opens the Evidence tab.
2.  Selects Upload Evidence.
3.  Chooses a file (CSV, JSON, TXT supported in MVP).
4.  Enters source/type and description.
5.  System stores the original safely.
6.  System calculates SHA-256 at intake.
7.  Evidence is registered in the database.
8.  Processing status is shown: uploaded, processing, processed,
    partial, failed.
9.  Investigator can view the hash and upload details.

## Flow C --- Parse and normalize

1.  Processing worker/service identifies supported format.
2.  Parser validates structure and required columns/fields.
3.  Records are converted to normalized events.
4.  Original fields are retained as raw record data or a reference.
5.  Parser warnings are saved.
6.  Events become visible in the case Events view.
7.  Unsupported/malformed records are reported rather than silently
    dropped.

## Flow D --- Analyze

1.  System runs MVP analysis rules.
2.  Candidate contradictions are created.
3.  Each candidate includes rule ID, explanation, evidence references,
    compared fields, and limitations.
4.  The investigator opens a candidate and reviews the underlying
    records.
5.  Investigator resolves, dismisses, or leaves the candidate
    unresolved.
6.  Every decision and note is recorded in audit history.

## Flow E --- Hypothesis

1.  Investigator creates a hypothesis.
2.  Adds supporting evidence.
3.  Adds contradicting evidence.
4.  Adds limiting/uncertain evidence.
5.  Records alternative explanations.
6.  Writes an assessment.
7.  System shows evidence links and does not generate a definitive
    verdict.

## Flow F --- Report

1.  Investigator chooses Generate Report.
2.  System produces a report containing case information, evidence
    inventory, processing limitations, normalized events, findings,
    reliability profiles, hypotheses, notes, unresolved issues, and
    audit/review history.
3.  Report version is stored and can be exported.

------------------------------------------------------------------------

# 6. MVP Screens

## 1. Login

-   Email/username
-   Password
-   Secure session
-   MVP can use a single investigator role if RBAC would slow delivery;
    design the schema to expand later.

## 2. Dashboard

-   Active investigations
-   Evidence count
-   Unresolved contradiction candidates
-   Findings needing review
-   Recently updated cases

Avoid vanity charts. The dashboard should help the investigator decide
what to do next.

## 3. Investigations list

-   Case ID
-   Title
-   Type
-   Status
-   Priority
-   Updated date
-   Owner

Filters: status, type, priority, search.

## 4. New Investigation

Fields: - Title (required) - Description - Incident type - Priority -
Scope - Incident time range (optional) - Investigator/owner

## 5. Case Overview

-   Case summary
-   Status
-   Scope/questions
-   Evidence count
-   Processed events
-   Unresolved findings
-   Hypotheses
-   Latest activity

## 6. Evidence Vault

Table columns: - Evidence ID - File name - Source/type - Size - Hash -
Processing status - Uploaded by/date

Evidence detail: - Original metadata - SHA-256 - Provenance/acquisition
notes - Processing status and parser - Parser warnings - Extracted
events - Related findings - Qualitative reliability profile

## 7. Events

-   Unified normalized event table
-   Search/filter by event type, evidence, account, device, time
-   Show original timestamp and normalized timestamp side-by-side
-   Show uncertainty/timezone assumptions
-   Link back to original evidence and raw record

## 8. Findings / Contradiction Center

-   Finding ID
-   Type
-   Explanation
-   Severity/priority (investigative priority only, not proof)
-   Status
-   Evidence references
-   Rule used
-   Created date

Finding detail: - Compared observations - Rule explanation - Why the
candidate exists - Possible explanations - Limitations - Investigator
resolution and notes

## 9. Hypotheses

-   Hypothesis title
-   Description
-   Supporting evidence
-   Contradicting evidence
-   Limiting evidence
-   Alternative explanations
-   Investigator assessment
-   Status

## 10. Reports

-   Generate report
-   Report versions
-   Download/export
-   Report contents and limitations

## 11. Audit Trail

Log important actions: - Case created/updated - Evidence uploaded -
Evidence accessed/downloaded (where practical) - Parser executed -
Findings created/resolved - Hypothesis updated - Report generated - User
and timestamp

------------------------------------------------------------------------

# 7. Best Technology Stack

## Recommended stack for this project

### Frontend

-   **React**
-   **TypeScript**
-   **Vite**
-   **Tailwind CSS**
-   **shadcn/ui** (optional, use only if compatible and helpful)
-   **TanStack Query** for API state
-   **React Router**
-   **Cytoscape.js** later for evidence graphs
-   A timeline library or a small custom timeline in MVP

Why: React + TypeScript gives a maintainable interactive investigation
interface. Vite keeps local development fast. Tailwind makes a
consistent professional UI easier to build. Do not over-engineer the
frontend.

### Backend

-   **Python**
-   **FastAPI**
-   **Pydantic**
-   **SQLAlchemy 2**
-   **Alembic**

Why: Python is a strong choice for forensic parsing, data processing,
temporal reasoning, and evaluation. FastAPI provides a typed, testable
API and clean separation of routes, services, and analysis logic.

### Database

-   **PostgreSQL**

Use PostgreSQL for case data, evidence metadata, events, relationships,
findings, hypotheses, and audit history. Use JSONB for parser-specific
attributes and raw structured records when appropriate, but keep core
fields relational and queryable.

### File storage

MVP: - Protected local storage outside the public web root. - Separate
original-evidence and derived-output directories. - Database stores
storage identifiers/paths, not public URLs. - Prevent path traversal and
unsafe filenames. - Do not allow uploaded evidence to be executed or
served as active content.

Later: - S3-compatible object storage can be introduced if deployment
requires it.

### Background processing

MVP: - Use FastAPI background tasks only for small/simple processing if
appropriate, or a controlled job table/worker approach. - Keep parser
processing out of request-response code. - Processing status must be
visible and recoverable.

Later: - **Celery + Redis** for robust background queues and retries if
the processing workload grows. - Do not add Celery/Redis in the very
first implementation unless needed; reduce setup complexity.

### Reports

-   PDF generation: ReportLab
-   Optionally HTML report for the first MVP, then PDF export.

### Testing

-   **pytest**
-   **pytest-asyncio** where needed
-   API tests with FastAPI TestClient/httpx
-   Parser tests using fixture files
-   Unit tests for every reasoning rule
-   Integration tests for upload → parse → events → findings → report
-   Frontend tests can be added with Vitest/Testing Library

### DevOps

-   **Docker Compose** for reproducible development.
-   Docker services initially: frontend, backend, PostgreSQL.
-   Add worker/Redis later if background processing is required.
-   Git with meaningful commits.
-   `.env` and secrets never committed.

## Suggested versions

Use current stable compatible versions at project initialization rather
than hardcoding old versions in this document. Claude should verify
compatibility before creating the project.

------------------------------------------------------------------------

# 8. Suggested architecture

## MVP architecture (keep it simple)

Browser \| v React/Vite frontend \| v FastAPI API \| +-- Authentication
and authorization +-- Investigation service +-- Evidence service +--
Upload validation/storage service +-- Parser service +-- Normalization
service +-- Analysis/rule engine +-- Finding review service +--
Hypothesis service +-- Report service +-- Audit service \| v
PostgreSQL + protected evidence storage

For MVP, a modular monolith is preferred. Do not start with
microservices. Keep modules separated in code, but deploy as one backend
and one frontend.

## Future architecture

When processing large evidence: - API service - Queue - Isolated parser
workers - Analysis workers - PostgreSQL - Object storage - Optional
Redis - Optional Celery

------------------------------------------------------------------------

# 9. Database entities (initial model)

Use migrations and relational design. Proposed entities:

-   User
-   Investigation
-   InvestigationMember (future if multi-user case access)
-   EvidenceItem
-   EvidenceProvenance
-   EvidenceIntegrityRecord
-   ProcessingJob (can be simple initially)
-   ParsedArtifact
-   ForensicEvent
-   Entity
-   EntityRelationship (future graph support)
-   ContradictionFinding
-   FindingEvidenceLink
-   ReliabilityAssessment
-   EvidenceDependency
-   Hypothesis
-   HypothesisEvidenceLink
-   InvestigatorNote
-   Report
-   AuditLog

Do not create every table before the workflow needs it. Begin with the
minimal schema, then add entities incrementally. Keep IDs stable and use
migrations.

## Core relationships

-   Investigation has many evidence items.
-   Evidence item has many parsed artifacts/events.
-   Event belongs to a source evidence item.
-   Finding references two or more observations/evidence records.
-   Reliability assessment belongs to evidence item.
-   Hypothesis belongs to investigation.
-   Hypothesis links to evidence with a link type: supports,
    contradicts, limits.
-   Report belongs to investigation and has a version.
-   Audit log records important user/system actions.

------------------------------------------------------------------------

# 10. Initial normalized event schema

Example normalized event (illustrative):

``` json
{
  "event_id": "generated-id",
  "investigation_id": "case-id",
  "evidence_id": "evidence-id",
  "source_record_ref": "row-17",
  "source_type": "cloud_audit",
  "event_type": "file_download",
  "timestamp_original": "2026-11-27 10:42:00",
  "timestamp_utc": "2026-11-27T10:42:00Z",
  "timezone_assumption": "UTC",
  "time_uncertainty_seconds": null,
  "actor": "account-123",
  "device": "device-07",
  "source_ip": "192.0.2.20",
  "target": "confidential-file.pdf",
  "session_id": "session-abc",
  "attributes": {},
  "parser_warnings": []
}
```

This is only a sample. Use nullable fields and preserve raw source data.
Never invent a timezone when it is unknown; record an explicit
assumption or leave the normalized time unavailable.

------------------------------------------------------------------------

# 11. MVP analysis rules --- begin with a few high-quality rules

Do not attempt dozens of rules initially. Implement three or four
well-tested rules.

## Rule R1 --- Incompatible event ordering

Purpose: Identify a candidate when the supplied scenario defines that
one event must precede another, but normalized time intervals establish
the opposite order.

Requirements: - Events must be relevant and explicitly related. - Rules
must define expected order. - Time zones and uncertainty must be
considered. - If intervals overlap or uncertainty is too large, report
indeterminate rather than contradiction. - Explain the rule and include
both records.

## Rule R2 --- Mutually exclusive attribute claims

Purpose: Compare two records about the same entity and the same
contextual attribute.

Requirements: - Same entity resolution is sufficiently supported. - Same
context/field. - Values are defined as mutually exclusive by the rule. -
Missing values are not conflicts. - Different contexts must not be
incorrectly compared.

## Rule R3 --- Duplicate/derived evidence warning

Purpose: Warn when multiple evidence records are known to originate from
the same source.

Requirements: - MVP may use investigator-entered dependency links. -
Explain that linked artifacts may not be independent corroboration. - Do
not automatically lower a numeric confidence score.

## Rule R4 --- Claim lacks adequate support

Purpose: Optional MVP rule for investigator-authored claims.

Requirements: - Claims link to source observations. - System identifies
claims without direct or sufficient linked evidence as "needs
support." - Do not interpret unsupported as false.

Each rule must have: - Stable rule ID - Name - Description - Required
input - Comparison method - Conditions - Output - Limitations - Unit
tests - Version

------------------------------------------------------------------------

# 12. Finding data structure

Each finding should contain:

-   Finding ID
-   Investigation ID
-   Rule ID and version
-   Finding type
-   Title
-   Explanation
-   Status
-   Priority
-   Created timestamp
-   Evidence/observation references
-   Compared fields
-   Detection details
-   Potential explanations
-   Limitations
-   Investigator resolution
-   Resolution note
-   Reviewed by
-   Review timestamp

Statuses: - Unresolved - Under investigation - Explained - Confirmed
conflict - Dismissed - Insufficient evidence

The platform must distinguish: - Automated finding candidate -
Investigator-reviewed finding - Investigator-confirmed conflict

Never present an automated candidate as a confirmed fact.

------------------------------------------------------------------------

# 13. Reliability profile --- MVP design

Do not show a single "93% reliable" number.

Use a transparent, qualitative profile:

  Dimension           Values
  ------------------- ---------------------------------------------------
  Provenance          Documented / Partial / Unknown
  Integrity           Verified / Not verified / Unknown
  Completeness        Complete / Partial / Unknown
  Timestamp quality   Known / Uncertain / Unknown
  Context             Sufficient / Limited / Unknown
  Corroboration       Independent / Possibly dependent / None / Unknown

Each assessment: - has an explanation; - records who assigned it; -
records when it was assigned; - may be updated; - retains prior history.

The future research phase may explore a quantitative model. That model
must be validated and calibrated before interpreting values
probabilistically.

------------------------------------------------------------------------

# 14. Hypothesis workspace --- MVP

Hypotheses are investigator-authored and are not generated as verdicts.

Each hypothesis includes: - Title - Description - Status - Supporting
evidence links - Contradicting evidence links - Limiting/uncertain
evidence links - Alternative explanation - Investigator assessment -
Created/updated by - History

Example hypothesis: "An employee account was used to download the
confidential file."

Possible evidence relationships: - Supports: cloud download event
associated with account - Supports: browser artifact referencing same
file - Limits: device/operator identity not independently established -
Alternative: another person or device used the account

------------------------------------------------------------------------

# 15. Reporting requirements

The MVP report should include:

1.  Cover and case details
2.  Executive summary
3.  Scope and investigation questions
4.  Evidence inventory
5.  Integrity/provenance information
6.  Parser and processing limitations
7.  Normalized event summary
8.  Findings and contradictions
9.  Reliability/limitation profiles
10. Hypotheses and linked evidence
11. Investigator assessments
12. Unresolved issues
13. Further evidence recommendations
14. Report generation time/version
15. Disclaimer that automated findings are decision-support and require
    investigator review

Reports should cite evidence item IDs and, where possible, source record
references so readers can trace claims.

------------------------------------------------------------------------

# 16. Testing plan

## Unit tests

-   File hash calculation
-   Upload validation
-   CSV parser
-   JSON parser
-   Normalization
-   Timezone conversion
-   Timestamp interval creation
-   Temporal rule logic
-   Attribute contradiction logic
-   Finding status transitions
-   Evidence dependency warnings
-   Report rendering

## Integration tests

-   Create case
-   Upload supported evidence
-   Parse evidence
-   View normalized events
-   Run analysis
-   Create finding
-   Resolve finding
-   Create hypothesis
-   Link evidence
-   Generate report

## Security tests

-   Unauthorized case access
-   Upload path traversal attempts
-   Unsafe filename handling
-   MIME/content mismatch
-   Malformed CSV/JSON
-   Oversized files
-   ZIP/decompression risks if archive support is later added
-   Stored XSS through evidence names or notes
-   IDOR across case/evidence endpoints
-   Authentication/session tests
-   Authorization tests

## Acceptance test

Use a synthetic investigation with: - 2--5 evidence sources - A known
consistent event - A known conflict - A timestamp uncertainty case -
Duplicate/derived records - At least one incomplete evidence source

Expected outputs must be defined in advance and compared against actual
system results.

------------------------------------------------------------------------

# 17. Evaluation plan for the academic project

The project should be experimentally evaluated, not only demonstrated.

## Metrics

### Contradiction detection

-   Precision
-   Recall
-   F1
-   False-positive rate

### Temporal reasoning

-   Accuracy of ordering classifications
-   Correct handling of overlapping intervals
-   Correct detection of known offsets

### Dependency awareness

-   Number of duplicate/dependent records correctly identified
-   Reduction in incorrect independent-corroboration assumptions in
    controlled cases

### Investigator workflow

-   Time to locate conflicts
-   Time to identify unresolved questions
-   Finding review accuracy
-   User task success

### Usability

-   Short usability questionnaire
-   Task completion
-   User-reported clarity of explanations

## Experimental baselines

Compare the proposed reasoning workflow against: - Manual review without
system support - Simple timestamp/value comparison baseline - Proposed
uncertainty/dependency-aware analysis

Avoid claiming superiority unless experiments support it.

------------------------------------------------------------------------

# 18. Visual design direction

## Desired style

-   Professional digital forensic software
-   Dark, restrained interface
-   High contrast
-   Minimal decorative charts
-   Dense information, but readable
-   Clear separation of facts, automated candidates, hypotheses, and
    conclusions
-   Evidence traceability visible everywhere

## Suggested colors

-   Background: deep slate/charcoal
-   Panels: dark navy/slate
-   Primary: restrained blue
-   Success: muted green
-   Warning: amber
-   Critical: restrained red
-   Text: white/light gray

Do not use color alone to communicate status. Include labels and
icons/accessibility text.

## UX priorities

1.  Investigator knows which case they are in.
2.  Every finding links to its source evidence.
3.  Original and normalized timestamps are easy to compare.
4.  Automated analysis is clearly labeled.
5.  Uncertainty is not hidden.
6.  Conflicts are easy to review.
7.  The investigator can record reasoning.
8.  Reports are traceable.

------------------------------------------------------------------------

# 19. Development phases and milestones

## Milestone 0 --- Project setup

-   Repository setup
-   Frontend/backend scaffold
-   Docker Compose
-   Database connection
-   Environment configuration
-   Health checks
-   README

## Milestone 1 --- Case management

-   Authentication
-   Create/list/view/edit cases
-   Case status
-   Basic dashboard

## Milestone 2 --- Evidence intake

-   Upload CSV/JSON/TXT
-   Protected storage
-   SHA-256
-   Evidence registry
-   Upload validation
-   Evidence detail

## Milestone 3 --- Parsing and events

-   Parser interface
-   CSV parser
-   JSON parser
-   Supported event schema
-   Normalized event storage
-   Parser warnings
-   Events table and filters

## Milestone 4 --- First reasoning rules

-   Temporal intervals
-   Rule R1
-   Rule R2
-   Finding records
-   Finding details and review statuses

## Milestone 5 --- Reliability and dependency

-   Qualitative evidence profiles
-   Manual dependency links
-   Dependency warning display

## Milestone 6 --- Hypothesis workspace

-   Create hypotheses
-   Link evidence
-   Support/contradict/limit roles
-   Alternative explanations
-   Investigator notes

## Milestone 7 --- Reporting

-   Report generation
-   Evidence references
-   Findings
-   Hypotheses
-   Limitations
-   Report versions

## Milestone 8 --- Validation

-   Synthetic scenario dataset
-   Unit/integration/security tests
-   Evaluation metrics
-   Documentation
-   Demo case

Build each milestone, test it, and review it before moving on. Do not
have Claude implement all milestones in one giant change.

------------------------------------------------------------------------

# 20. Repository organization (proposed)

Keep the repository straightforward. The exact structure may be adjusted
during scaffolding, but preserve clear separation of responsibilities.

``` text
dcris/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── investigations/
│   │   │   ├── evidence/
││   │   │   ├── events/
││   │   │   ├── findings/
││   │   │   ├── hypotheses/
││   │   │   └── reports/
││   │   ├── services/
││   │   └── types/
││   └── ...
├── backend/
│   ├── app/
│   │   ├── api/
││   │   ├── core/
││   │   ├── models/
││   │   ├── schemas/
││   │   ├── services/
││   │   ├── parsers/
││   │   ├── normalization/
││   │   ├── analysis/
││   │   │   ├── temporal/
││   │   │   ├── contradictions/
││   │   │   ├── reliability/
││   │   │   └── dependencies/
││   │   ├── reports/
││   │   └── tests/
││   └── ...
├── storage/
│   └── (protected evidence storage; never served as public static files)
├── docs/
│   ├── project-blueprint.md
│   ├── architecture.md
│   ├── data-model.md
│   └── testing.md
├── docker-compose.yml
├── .env.example
└── README.md
```

Never put evidence files inside the frontend public directory.

------------------------------------------------------------------------

# 21. API concepts (initial)

Use REST-style endpoints. Exact endpoint names can be refined during
implementation.

## Investigations

-   POST `/api/investigations`
-   GET `/api/investigations`
-   GET `/api/investigations/{id}`
-   PATCH `/api/investigations/{id}`

## Evidence

-   POST `/api/investigations/{id}/evidence`
-   GET `/api/investigations/{id}/evidence`
-   GET `/api/evidence/{id}`
-   GET `/api/evidence/{id}/events`
-   POST `/api/evidence/{id}/process` (if processing can be retried)

## Events

-   GET `/api/investigations/{id}/events`
-   GET `/api/events/{id}`

## Findings

-   GET `/api/investigations/{id}/findings`
-   GET `/api/findings/{id}`
-   PATCH `/api/findings/{id}/status`
-   POST `/api/findings/{id}/notes`

## Hypotheses

-   POST `/api/investigations/{id}/hypotheses`
-   GET `/api/investigations/{id}/hypotheses`
-   PATCH `/api/hypotheses/{id}`
-   POST `/api/hypotheses/{id}/evidence-links`

## Reports

-   POST `/api/investigations/{id}/reports`
-   GET `/api/investigations/{id}/reports`
-   GET `/api/reports/{id}/download`

## Audit

-   GET `/api/investigations/{id}/audit`

Implement authorization for every endpoint. Do not rely only on frontend
route hiding.

------------------------------------------------------------------------

# 22. Sample data for the first demo

Use fictional/synthetic data. Do not use real people's private data.

## Case

Case: DF-001 --- Suspected Confidential File Download

## Example event records

Create a small fixture with approximately 15--30 events across: - Cloud
audit - Browser download artifacts - Endpoint log records -
Authentication records

Include: - Several events that are consistent - One deliberately
designed conflict - One clock offset or uncertainty case - A pair of
duplicated/derived records - One incomplete evidence source

Define ground truth in a separate test fixture file so the analysis can
be evaluated.

The sample must be clearly labeled as synthetic demo data.

------------------------------------------------------------------------

# 23. Rules for AI-assisted development (Claude)

Claude is the coding assistant. It must work incrementally and follow
this project specification.

## Non-negotiable instructions

-   Read this project blueprint before implementing.
-   Start with Milestone 0 only.
-   Do not build all features at once.
-   Do not silently change the project scope.
-   Do not add features that are not requested or necessary for the
    current milestone.
-   Use maintainable modular code, but do not over-engineer.
-   Do not build microservices for MVP.
-   Do not introduce AI/LLM forensic conclusions.
-   Do not invent evidence or results.
-   Preserve original uploaded evidence.
-   Clearly separate raw evidence, derived artifacts, normalized events,
    automated findings, and investigator conclusions.
-   Automated finding candidates must never be displayed as confirmed
    facts.
-   Explain assumptions before implementing ambiguous parser or
    reasoning behavior.
-   Write tests for implemented logic.
-   Run tests and lint/build checks before claiming completion.
-   If a test fails, diagnose and fix it; do not conceal it.
-   Update README and milestone documentation.
-   Provide a summary of files changed, functionality added, tests run,
    and remaining issues at the end of each milestone.
-   Stop after the milestone and wait for the user to review/approve the
    next milestone.

## Claude's first task

Implement **Milestone 0 --- Project Setup only**.

Before coding: 1. Inspect the existing directory/repository. 2. If it is
empty, scaffold the project. 3. If it contains files, do not overwrite
or delete them without approval. 4. Propose a minimal folder structure.
5. Confirm the selected stack and compatible current stable versions. 6.
Identify setup risks.

Then implement only: - Frontend React + TypeScript + Vite scaffold -
Backend FastAPI scaffold - PostgreSQL configuration - Docker Compose for
frontend/backend/database - `.env.example` - Health-check endpoint -
Basic README with startup instructions - Basic frontend shell - A clean,
professional dark forensic theme foundation

Do not yet implement case management, uploads, parsers, forensic rules,
findings, hypotheses, reports, or advanced UI.

After Milestone 0: - run relevant checks; - report how to start the
project; - list files created/changed; - state tests/checks and their
results; - stop and wait for approval.

------------------------------------------------------------------------

# 24. Claude milestone prompt template

Use this prompt for each milestone after setup:

> Read `docs/project-blueprint.md` and the current milestone plan.
> Inspect the existing implementation and tests first. Implement **only
> the next approved milestone**. Do not rewrite completed milestones or
> introduce unrelated features. Preserve the original evidence and keep
> raw evidence, extracted artifacts, normalized events, automated
> findings, and investigator conclusions separate. Explain all
> assumptions. Add tests for new functionality, run all relevant tests
> and build/lint checks, update documentation, and report changed files,
> functionality, tests, and remaining issues. Do not proceed to the next
> milestone until I approve.

------------------------------------------------------------------------

# 25. Suggested first commands and workflow

Do not assume Claude should execute destructive commands automatically.

1.  Create a new repository named `dcris` or another approved name.
2.  Open the repository in Claude Code.
3.  Place this blueprint at `docs/project-blueprint.md`.
4.  Commit the blueprint before implementation.
5.  Give Claude the "Claude's first task" instructions in Section 23.
6.  Review Milestone 0 carefully.
7.  Run the application locally.
8.  Commit the completed milestone.
9.  Approve Milestone 1 only after setup is stable.

Use Git milestones/commits so each phase can be reviewed or reverted.

------------------------------------------------------------------------

# 26. Project definition of done

The MVP is considered complete when a demonstrable investigation can
flow from case creation through evidence import, parsing, normalization,
conflict detection, investigator review, hypothesis evaluation, and
evidence-linked reporting.

The final project must: - solve a clearly defined forensic reasoning
problem; - have a functional web application; - preserve evidence and
traceability; - provide explainable analysis; - identify uncertainty and
limitations; - have a tested reasoning engine; - be evaluated using
controlled scenarios; - have documentation and a reproducible setup; -
be secure enough for a controlled academic demonstration.

------------------------------------------------------------------------

# 27. Final guidance

**Start small and make the first vertical slice work.**

The first vertical slice should be:

1.  Create case.
2.  Upload one supported CSV.
3.  Preserve it and calculate its hash.
4.  Parse rows into normalized events.
5.  Run one clearly defined temporal contradiction rule.
6.  Display the finding with source-record links.
7.  Let an investigator review and resolve it.

Once that works end-to-end, expand the project in controlled milestones.

**The goal is not to build a huge forensic platform immediately. The
goal is to build a reliable, explainable forensic reasoning core and
gradually turn it into a complete investigation system.**
