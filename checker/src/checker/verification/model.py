"""The model's one job in Verification: look at checks that code already verified and say which ones look wrong.

The request holds no value, only generic labels, opaque tokens (equal text gets the same token) and similarity numbers.
The response is a ref and a reason, nothing else: there is no field in which a model could write a status.
"""

from dataclasses import dataclass
from typing import Protocol


class ModelRefused(Exception):
    """The model declined to answer."""


@dataclass(frozen=True)
class FlagRow:
    ref: str
    label: str  # the generic label from the catalog, never a person's name
    group: str
    tag: str
    tokens: tuple[str, ...]  # one opaque token per value compared, such as "V1"
    similarity: float | None


@dataclass(frozen=True)
class FlagRequest:
    rows: tuple[FlagRow, ...]


@dataclass(frozen=True)
class FlagProposal:
    ref: str
    reason: str


@dataclass(frozen=True)
class FlagResponse:
    proposals: tuple[FlagProposal, ...]


class VerificationModel(Protocol):
    def flag(self, request: FlagRequest) -> FlagResponse: ...
