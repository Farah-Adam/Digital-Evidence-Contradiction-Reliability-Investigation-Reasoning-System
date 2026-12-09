# Supported evidence formats and normalization (parsers v1.0.0)

Only the formats below are parsed. Anything else is either rejected at upload (wrong file
type) or stored and reported, never silently "interpreted". Every upload is limited to
10 MiB (`DCRIS_MAX_UPLOAD_BYTES`) and must be UTF-8 text (an optional BOM is accepted; NUL
bytes and invalid UTF-8 fail processing, but the original is still preserved).

| Extension | Parser | Accepted structure |
|---|---|---|
| `.csv` | `csv-records` 1.0.0 | Header row and one record per row (RFC 4180 quoting; quoted multi-line fields are allowed). Duplicate or empty column names fail the file. Rows with too few or too many values are kept, with a warning. |
| `.json` | `json-records` 1.0.0 | An array of objects, an object with an `events` or `records` array, or JSON Lines. Non-object items are rejected and reported. `NaN`/`Infinity` are refused. Nesting is limited to 20 levels. |
| `.txt` | `txt-line-records` 1.0.0 | One record per line: `<timestamp> <event_type> key=value ...`, where values may be `"quoted"`. `#` starts a comment. Lines in any other shape are **not** turned into events; they are counted as rejected. |

Limits per file: 50,000 records, 200 CSV columns, 10,000 characters per field. The raw record
text stored with each event is truncated at 4,000 characters.

## Field mapping (case-insensitive)

| Normalized field | Accepted source names |
|---|---|
| timestamp | `timestamp`, `time`, `datetime`, `event_time`, `@timestamp`, `ts` |
| event_type | `event_type`, `event`, `action`, `activity`, `type` (lower-cased, `[^a-z0-9_.-]` becomes `_`) |
| actor | `actor`, `account`, `user`, `username`, `user_name` |
| device | `device`, `host`, `hostname`, `computer` |
| source_ip | `source_ip`, `src_ip`, `client_ip`, `ip`, `ip_address` (must be a valid IPv4/IPv6 address) |
| target | `target`, `file`, `filename`, `resource`, `object`, `path`, `url` |
| session_id | `session_id`, `session`, `sid` |
| correlation_id | `correlation_id`, `request_id`, `operation_id` |

Every other field is preserved unchanged in `attributes`. Missing fields stay empty; nothing is
inferred from other fields.

## Timestamps

Accepted values:
- ISO 8601 style: `YYYY-MM-DD`, `YYYY-MM-DD[T ]HH:MM[:SS[.fraction]]`, with an optional `Z`, `UTC`
  or `±HH[:MM]` offset.
- Unix epoch: 10 digits (seconds) or 13 digits (milliseconds).

Ambiguous forms (such as `03/04/2026`) are rejected rather than guessed.

Each event gets a **UTC interval** `[ts_earliest, ts_latest]` that contains the true time:

| Timezone basis | When | Normalized UTC | Interval |
|---|---|---|---|
| `explicit_offset` | The record states an offset (or is epoch) | yes | point − clock … point + precision + clock |
| `declared_offset` | No offset in the record; the investigator declared a fixed offset for the evidence | yes, with the assumption recorded on the event | as above |
| `unknown` | No offset anywhere | **none** | the local time read at every real offset (UTC−12:00 … UTC+14:00): 26 hours wide |
| `missing` / `unparseable` | No usable timestamp | none | none |

- *Precision* comes from the source format: 1 s for whole seconds, 60 s for minutes, a day for
  date-only values, and 10⁻ⁿ s for n fractional digits.
- *Clock accuracy* is declared per evidence item (± seconds). **Unknown is not zero.** It is
  stored as unknown, and the temporal rules will not assert an ordering against an unknown clock.
- Declared offsets are fixed UTC offsets. Named zones (with DST rules) are deliberately not
  supported in the MVP.
- Timestamp quality: `known` means an explicit offset and a known clock; `uncertain` means a
  declared or unknown timezone, or an unknown clock; `unknown` means not placed in time.

Event IDs are deterministic (`uuid5(evidence_id, record_index)`), so re-processing the same
original, for example after a metadata correction, keeps event identities stable.
