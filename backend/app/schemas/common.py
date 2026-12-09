"""Shared field types and small models."""

import re
import uuid

from pydantic import AfterValidator, BaseModel, ConfigDict

# Control characters other than tab, newline and carriage return.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _reject_control_chars(value: str) -> str:
    if _CONTROL_CHARS.search(value):
        raise ValueError("must not contain control characters")
    return value


def _reject_line_breaks(value: str) -> str:
    if "\n" in value or "\r" in value or "\t" in value:
        raise ValueError("must be a single line")
    return value


reject_control_chars = AfterValidator(_reject_control_chars)
reject_line_breaks = AfterValidator(_reject_line_breaks)
# Note: when combining with StringConstraints, put the constraints FIRST in one flat
# Annotated[...]; nesting an Annotated that already has validators drops the constraints.


class StrictRequest(BaseModel):
    """Request bodies reject unknown fields, so clients cannot smuggle in e.g. an owner ID."""

    model_config = ConfigDict(extra="forbid")


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
