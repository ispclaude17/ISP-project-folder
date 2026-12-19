"""The sources a check looks values up in. In this project: a pretend registry holding made-up records."""

from dataclasses import dataclass
from typing import Protocol


class SourceUnavailable(Exception):
    """A source could not be reached."""


@dataclass(frozen=True)
class RegistryRecord:
    source: str  # "pan" | "gstin"
    key: str
    record_id: str
    name: str
    address: str | None = None


class Registry(Protocol):
    def lookup(self, source: str, key: str) -> RegistryRecord | None: ...


class InMemoryRegistry:
    def __init__(self, records: list[RegistryRecord]) -> None:
        self._records = {(r.source, r.key): r for r in records}

    def lookup(self, source: str, key: str) -> RegistryRecord | None:
        return self._records.get((source, key))


class DownRegistry:
    """Demo switch: the named sources (for example {"pan"}) are unreachable, the rest answer normally."""

    def __init__(self, inner: Registry, down: set[str]) -> None:
        self._inner, self._down = inner, down

    def lookup(self, source: str, key: str) -> RegistryRecord | None:
        if source in self._down:
            raise SourceUnavailable(source)
        return self._inner.lookup(source, key)
