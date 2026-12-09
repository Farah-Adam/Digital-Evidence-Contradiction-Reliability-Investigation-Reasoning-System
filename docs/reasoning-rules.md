# DCRIS reasoning rules (v1.0.0)

All rules are deterministic, pure functions over normalized events (`app/analysis/rules.py`).
Each rule has a stable ID and version, and its definitions, conditions and limitations are
served by `GET /api/analysis/rules`. Output is a **finding candidate**: it is never shown as a
confirmed fact, and it carries an investigator review status that is kept separate from the
automated content.

## Time model (used by R1)

Every event has a UTC interval `[earliest, latest]` that contains its true time (see
[`evidence-formats.md`](evidence-formats.md)). For an expected order "A before B":

| Result | Condition |
|---|---|
| consistent | `A.latest <= B.earliest` |
| **conflict** | `B.latest < A.earliest`, with both clock accuracies declared |
| indeterminate | the intervals overlap, **or** either source's clock accuracy is unknown |
| not comparable | an event has no usable timestamp |

An unknown timezone gives a 26-hour interval, so it is indeterminate unless the gap is larger
than that. Proximity in time alone is never a conflict.

## R1 — Incompatible event ordering

| Definition | Expected order | Related by |
|---|---|---|
| `R1.session-login-precedes-activity` | `login_success` / `login` / `session_start` before any non-auth event | same `session_id` |
| `R1.session-activity-precedes-logout` | any non-auth event before `logout` / `session_end` | same `session_id` |
| `R1.download-precedes-local-copy` | `file_download` before `file_copy` / `usb_copy` / `file_copy_to_removable` | same file base name (case-insensitive) |

Outputs:
- `temporal_ordering_conflict` (investigative priority *high*).
- `temporal_ordering_indeterminate` (priority *medium*). This is produced only when the recorded
  times *appear* reversed but uncertainty prevents a conclusion, and it is explicitly labelled
  "not a contradiction".

Every constrained pair's classification is counted in the analysis run summary.

## R2 — Mutually exclusive attribute values

| Definition | Entity | Attribute | Context |
|---|---|---|---|
| `R2.session-single-account` | `session_id` | actor | both records within 24 h |
| `R2.correlated-operation-single-{actor,target,device,source-ip}` | `correlation_id` | that attribute | same operation |

Values are compared after normalization: case-insensitive, file names by base name, IPs in
canonical form. Missing values are never conflicts. Only these definitions are checked: for
example, a session's IP address changing is **not** treated as a contradiction. Each
(entity, attribute) produces one `attribute_conflict` finding.

## R3 — Evidence dependency warning

Each investigator-declared link (`duplicate_of`, `derived_from`, `shared_source`,
`dependent_on`) produces an `evidence_dependency` warning with a count of apparently repeated
records. Whenever an R1/R2 finding involves events from linked items, its limitations also say
they are not independent. No numeric confidence is adjusted.

## R4 — Unsupported claim (Phase C)

A hypothesis with no supporting evidence links is flagged `unsupported_claim` ("needs
evidence"), never "false". A hypothesis supported only by mutually dependent evidence is noted
as lacking independent support.

## Persistence and review

- Findings are matched across runs by fingerprint (rule, definition, type, and the specific
  records). A re-detected finding keeps its reference and review. A finding that is no longer
  produced is marked *no longer detected*, never deleted.
- Review statuses: unresolved, under investigation, explained, confirmed conflict, dismissed,
  insufficient evidence. Explained, confirmed, dismissed and insufficient evidence require a
  resolution note. Every change and comment is kept in `finding_reviews` and in the audit log.

## Reliability (qualitative)

Six dimensions: provenance, integrity, completeness, timestamp quality, context and
corroboration. Each takes an enumerated value **and a required reason**. Assessments are
append-only, so the latest is current and the rest are history. The system can offer
observations (for example "SHA-256 matched at …", or "N records rejected"), but it suggests
`unknown` wherever it cannot know. There are no scores or percentages.
