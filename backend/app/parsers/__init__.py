"""Evidence parsers (Milestone 3).

Only the formats documented in ``docs/evidence-formats.md`` are parsed. Each parser turns
the decoded text of an original evidence file into ``RawRecord`` objects that keep a
reference back to the exact source record. Normalization into forensic events happens in
``app.normalization``; parsers never interpret timestamps or invent values.
"""

from app.parsers.base import ParseError, ParseOutput, RawRecord
from app.parsers.registry import PARSERS, get_parser

__all__ = ["PARSERS", "ParseError", "ParseOutput", "RawRecord", "get_parser"]
