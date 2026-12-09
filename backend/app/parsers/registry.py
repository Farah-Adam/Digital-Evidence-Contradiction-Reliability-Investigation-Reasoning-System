from app.parsers.base import Parser
from app.parsers.csv_parser import CsvParser
from app.parsers.json_parser import JsonParser
from app.parsers.txt_parser import TxtLineParser

PARSERS: tuple[Parser, ...] = (CsvParser(), JsonParser(), TxtLineParser())

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    extension for parser in PARSERS for extension in parser.extensions
)


def get_parser(extension: str) -> Parser | None:
    extension = extension.lower()
    for parser in PARSERS:
        if extension in parser.extensions:
            return parser
    return None
