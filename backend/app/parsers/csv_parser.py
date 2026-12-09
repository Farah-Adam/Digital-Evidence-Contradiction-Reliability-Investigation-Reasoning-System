"""CSV parser: a header row followed by one record per row (RFC 4180 quoting)."""

import csv
import io

from app.parsers.base import (
    MAX_COLUMNS,
    MAX_FIELD_CHARS,
    MAX_RECORDS,
    ParseError,
    ParseOutput,
    RawRecord,
    truncate,
)

# The csv module's limit is global; allow one field slightly over our own per-field limit so
# that we can report truncation ourselves instead of failing the whole file.
csv.field_size_limit(MAX_FIELD_CHARS * 10)


class CsvParser:
    name = "csv-records"
    version = "1.0.0"
    extensions: tuple[str, ...] = (".csv",)
    description = "CSV with a header row; one event per row."

    def parse(self, text: str) -> ParseOutput:
        output = ParseOutput(parser=self.name, version=self.version, records=[])
        # The reader consumes exactly these lines, so reader.line_num indexes into them and
        # each record's original text (including quoted multi-line fields) is recoverable.
        lines = io.StringIO(text, newline="").readlines()
        reader = csv.reader(lines, strict=True)

        try:
            header = next(reader)
        except StopIteration:
            raise ParseError("The CSV file is empty.") from None
        except csv.Error as exc:
            raise ParseError(f"Malformed CSV header: {exc}.") from exc

        names = [name.strip() for name in header]
        if not any(names):
            raise ParseError("The CSV header row is empty.")
        if len(names) > MAX_COLUMNS:
            raise ParseError(f"Too many columns ({len(names)}; the limit is {MAX_COLUMNS}).")
        if any(not name for name in names):
            raise ParseError("The CSV header contains an empty column name.")
        lowered = [name.lower() for name in names]
        if len(set(lowered)) != len(lowered):
            raise ParseError("The CSV header contains duplicate column names.")

        previous_line = reader.line_num
        row_number = 1  # the header is row 1
        try:
            for row in reader:
                start, previous_line = previous_line, reader.line_num
                row_number += 1
                if not row or all(not cell.strip() for cell in row):
                    continue  # blank line
                if len(output.records) >= MAX_RECORDS:
                    output.warn(f"Record limit reached ({MAX_RECORDS}); remaining rows ignored.")
                    output.rejected += 1
                    break
                raw = truncate("".join(lines[start:previous_line]).rstrip("\r\n"))
                ref = f"row {row_number} (line {start + 1})"
                warnings: list[str] = []
                if len(row) != len(names):
                    warnings.append(
                        f"Row has {len(row)} values but the header has {len(names)} columns."
                    )
                fields: dict[str, object] = {}
                for name, value in zip(names, row, strict=False):
                    if len(value) > MAX_FIELD_CHARS:
                        warnings.append(f"Value of '{name}' truncated to {MAX_FIELD_CHARS} chars.")
                        value = value[:MAX_FIELD_CHARS]
                    fields[name] = value
                if len(row) > len(names):
                    fields["_extra_values"] = row[len(names) :]
                output.records.append(
                    RawRecord(
                        index=len(output.records) + 1,
                        ref=ref,
                        fields=fields,
                        raw=raw,
                        warnings=warnings,
                    )
                )
        except csv.Error as exc:
            raise ParseError(f"Malformed CSV near line {reader.line_num}: {exc}.") from exc

        if not output.records:
            output.warn("The CSV file has a header but no data rows.")
        return output
