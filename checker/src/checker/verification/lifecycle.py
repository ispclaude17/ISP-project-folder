"""The rule lifecycle: suggest from repeated differences, replay over stored Runs, approve, version, switch off.

Everything here is code. The model's only part is `RuleProposer.propose`, which sees one guarded fragment pair and can only
answer with a rule from the closed list for that same pair. It cannot approve, apply, or write a status.
"""

import dataclasses
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any, Protocol

from .matching import normalise
from .models import VerificationResult
from .rules import RULE_TYPES, Rule, RuleSet, compare, conflict_between, risk_of
from .verify import Settings, _bands, _catalog

SUGGEST_AFTER_CASES = 3
MAX_FRAGMENT_WORDS = 3


# ---- stored runs ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class StoredCheck:
    check_id: str
    status: str
    values: dict[str, str]


@dataclass(frozen=True)
class StoredRun:
    run_id: str
    case_id: str
    business_type: str
    planted: bool  # a made-up case with a fault planted on purpose
    people: tuple[str, ...]  # declared people, whose words are never sent to the model
    handled_by: frozenset[str]  # analysts who handled the case
    checks: tuple[StoredCheck, ...]


def stored_run(result: VerificationResult, *, run_id: str, case_id: str, business_type: str, planted: bool = False,
               people: tuple[str, ...] = (), handled_by: frozenset[str] = frozenset()) -> StoredRun:
    checks = tuple(StoredCheck(c.id, c.status, dict(c.values)) for c in result.checks)
    return StoredRun(run_id, case_id, business_type, planted, people, handled_by, checks)


def _measures() -> dict[str, str]:
    """Which catalog checks are name or address comparisons, and which kind. Nothing else can ever be replayed."""
    out: dict[str, str] = {}
    for spec in _catalog()["checks"]:
        if spec["kind"] == "agree":
            out[spec["id"]] = spec.get("measure", "name")
        elif spec["kind"] in ("declared_name", "registry"):
            out[spec["id"]] = "name"
    out["intake_conflict"] = "name"  # Intake's business-name conflict: a rule may explain it, never a plain similarity
    return out


def _measure_of(check_id: str) -> str | None:
    return _measures().get(check_id.split(":")[0])


# ---- replay -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ReplayItem:
    run_id: str
    check_id: str
    before: str
    after: str


@dataclass(frozen=True)
class Replay:
    moved: tuple[ReplayItem, ...]  # needs_review -> verified
    other_changes: tuple[ReplayItem, ...]  # any other change at all
    planted_total: int
    planted_caught: int  # planted runs that still have at least one check that is not verified
    blocked: bool
    reasons: tuple[str, ...]


def replay(candidate: RuleSet, runs: list[StoredRun], settings: Settings) -> Replay:
    moved: list[ReplayItem] = []
    other: list[ReplayItem] = []
    planted_total = planted_caught = 0
    reasons: list[str] = []
    for run in runs:
        statuses = []
        for c in run.checks:
            measure = _measure_of(c.check_id)
            after = c.status
            if measure and len(c.values) >= 2:
                cmp = compare(list(c.values.values()), measure, _bands(measure, settings), run.business_type, candidate)
                after = cmp.status
                if c.check_id.startswith("intake_conflict") and not (cmp.status == "verified" and cmp.applied):
                    after = c.status
            statuses.append(after)
            if after != c.status:
                item = ReplayItem(run.run_id, c.check_id, c.status, after)
                (moved if (c.status, after) == ("needs_review", "verified") else other).append(item)
                if run.planted and after == "verified" and "A planted mismatch would become verified." not in reasons:
                    reasons.append("A planted mismatch would become verified.")
        if run.planted:
            planted_total += 1
            planted_caught += any(s not in ("verified", "not_checked") for s in statuses)
    if other:
        reasons.append(f"{len(other)} item(s) would change in a way other than needs_review to verified.")
    return Replay(tuple(moved), tuple(other), planted_total, planted_caught, bool(reasons), tuple(reasons))


# ---- suggestions ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ProposalRequest:
    """All the model ever sees for a suggestion: one fragment pair and whether it came from names or addresses."""

    kind: str
    a: str
    b: str


@dataclass(frozen=True)
class ProposedRule:
    type: str
    find: str
    replace: str


class RuleProposer(Protocol):
    def propose(self, request: ProposalRequest) -> ProposedRule | None: ...


_TOKEN = re.compile(r"\[[A-Z]+_?\d*\]")


def _fragment_pairs(run: StoredRun) -> set[tuple[str, str, str]]:
    """(kind, a, b) for every needs_review comparison whose values differ by one short fragment. Guards: ADR 0007."""
    people_words = {w for p in run.people for w in normalise(p).split()}
    found: set[tuple[str, str, str]] = set()
    for c in run.checks:
        measure = _measure_of(c.check_id)
        if measure is None or c.status != "needs_review":
            continue
        values = list(c.values.values())
        if any(_TOKEN.search(v) for v in values):
            continue
        for i, x in enumerate(values):
            for y in values[i + 1 :]:
                wx, wy = normalise(x).split(), normalise(y).split()
                ops = [o for o in SequenceMatcher(None, wx, wy).get_opcodes() if o[0] != "equal"]
                if len(ops) != 1 or ops[0][0] != "replace":
                    continue
                _, i1, i2, j1, j2 = ops[0]
                fa, fb = wx[i1:i2], wy[j1:j2]
                words = fa + fb
                if len(fa) > MAX_FRAGMENT_WORDS or len(fb) > MAX_FRAGMENT_WORDS:
                    continue
                if any(re.search(r"\d", w) for w in words) or any(w in people_words for w in words):
                    continue
                a, b = sorted((" ".join(fa), " ".join(fb)))
                found.add((measure, a, b))
    return found


# ---- the book ---------------------------------------------------------------------------------------------------

class RuleError(Exception):
    """A refused action. The message says why in plain words and never contains a name or address."""


@dataclass(frozen=True)
class Analyst:
    id: str
    name: str
    role: str  # only "analyst" may act


@dataclass(frozen=True)
class Version:
    number: int
    action: str  # "approve" | "edit" | "switch_off"
    rule_id: str
    who: str
    at: datetime
    why: str
    rules: tuple[Rule, ...]  # the approved and switched-off rules as they stood in this version


@dataclass
class BookState:
    rules: dict[str, Rule] = field(default_factory=dict)
    versions: list[Version] = field(default_factory=list)


class RuleRepo(Protocol):
    def load(self) -> BookState: ...
    def save(self, state: BookState) -> None: ...


class MemoryRepo:
    def __init__(self) -> None:
        self.state = BookState()

    def load(self) -> BookState:
        return self.state

    def save(self, state: BookState) -> None:
        self.state = state


class RuleBook:
    def __init__(self, repo: RuleRepo | None = None, settings: Settings = Settings(), clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._repo, self._settings, self._clock = repo or MemoryRepo(), settings, clock
        self._s = self._repo.load()

    # reading
    def current(self) -> RuleSet:
        return self.at(self._s.versions[-1].number) if self._s.versions else RuleSet()

    def at(self, version: int) -> RuleSet:
        v = next(v for v in self._s.versions if v.number == version)
        return RuleSet(v.number, v.rules)

    def versions(self) -> list[Version]:
        return list(self._s.versions)

    def pending(self) -> list[Rule]:
        return [r for r in self._s.rules.values() if r.status == "pending"]

    def rejected(self) -> list[Rule]:
        return [r for r in self._s.rules.values() if r.status == "rejected"]

    def rule(self, rule_id: str) -> Rule:
        return self._s.rules[rule_id]

    # suggestions
    def find_suggestions(self, runs: list[StoredRun], proposer: RuleProposer) -> None:
        cases: dict[tuple[str, str, str], dict[str, StoredRun]] = {}
        for run in runs:
            for pair in _fragment_pairs(run):
                cases.setdefault(pair, {})[run.case_id] = run
        for (kind, a, b), by_case in sorted(cases.items()):
            if len(by_case) < SUGGEST_AFTER_CASES or self._known(kind, a, b):
                continue
            proposed = proposer.propose(ProposalRequest(kind, a, b))
            if proposed is None or proposed.type not in RULE_TYPES or {normalise(proposed.find), normalise(proposed.replace)} != {a, b}:
                continue  # outside the closed list, or not the pair it was shown: discarded
            types = {r.business_type for r in by_case.values()}
            self._add(Rule(
                self._next_id(), proposed.type, normalise(proposed.find), normalise(proposed.replace), kind,
                types.pop() if len(types) == 1 else None, approver="", status="pending", cases=len(by_case),
                source_analysts=frozenset().union(*(r.handled_by for r in by_case.values())),
            ))

    def _known(self, kind: str, a: str, b: str) -> bool:
        return any(r.field_kind == kind and {r.find, r.replace} == {a, b} and r.status != "off" for r in self._s.rules.values())

    # hand-written
    def draft(self, who: Analyst, type_: str, find: str, replace: str, field_kind: str, business_type: str | None, why: str) -> Rule:
        self._need_analyst(who)
        if type_ not in RULE_TYPES:
            raise RuleError("That rule type is not on the list.")
        rule = Rule(self._next_id(), type_, normalise(find), normalise(replace), field_kind, business_type, approver="", status="pending",
                    source_analysts=frozenset({who.id}))  # the drafter is a source: they cannot approve their own rule
        self._add(rule)
        return rule

    # decisions
    def approve(self, rule_id: str, who: Analyst, why: str, runs: list[StoredRun]) -> Rule:
        self._need_analyst(who)
        rule = self.rule(rule_id)
        if rule.status != "pending":
            raise RuleError("Only a pending rule can be approved.")
        if not why.strip():
            raise RuleError("A reason is required.")
        if who.id in rule.source_analysts:
            raise RuleError("The analyst whose case produced the suggestion cannot approve it.")
        if who.id in rule.approver_ids:
            raise RuleError("A second, different analyst must approve this rule.")
        for other in self._s.rules.values():
            if other.status == "approved" and conflict_between(rule, other):
                raise RuleError(f"This rule would conflict with {other.id}.")
        report = self.preview(rule_id, runs)
        if report.blocked:
            raise RuleError("The replay is blocked: " + " ".join(report.reasons))
        ids, names = rule.approver_ids + (who.id,), rule.approver_names + (who.name,)
        needed = 1 if risk_of(rule) == "low" else 2
        if len(ids) < needed:
            return self._put(dataclasses.replace(rule, approver_ids=ids, approver_names=names, approver=" and ".join(names)))
        done = self._put(dataclasses.replace(rule, status="approved", approver_ids=ids, approver_names=names, approver=" and ".join(names)))
        self._version("approve", done, who, why)
        return done

    def preview(self, rule_id: str, runs: list[StoredRun]) -> Replay:
        """Replay this rule, added to the approved ones, over the stored Runs. Changes nothing."""
        rule = self.rule(rule_id)
        live = tuple(r for r in self._s.rules.values() if r.status == "approved" and r.id != rule_id)
        return replay(RuleSet(0, live + (dataclasses.replace(rule, status="approved"),)), runs, self._settings)

    def reject(self, rule_id: str, who: Analyst, why: str) -> Rule:
        self._need_analyst(who)
        if not why.strip():
            raise RuleError("A reason is required.")
        return self._put(dataclasses.replace(self.rule(rule_id), status="rejected", reason=why))

    def edit_scope(self, rule_id: str, who: Analyst, field_kind: str, business_type: str | None, why: str) -> Rule:
        """A changed scope is a different rule: it goes back to pending, with no approvals, and must be approved again."""
        self._need_analyst(who)
        edited = self._put(dataclasses.replace(
            self.rule(rule_id), field_kind=field_kind, business_type=business_type, status="pending", approver="", approver_ids=(), approver_names=(),
        ))
        self._version("edit", edited, who, why)
        return edited

    def switch_off(self, rule_id: str, who: Analyst, why: str) -> Rule:
        self._need_analyst(who)
        off = self._put(dataclasses.replace(self.rule(rule_id), status="off"))
        self._version("switch_off", off, who, why)
        return off

    # internals
    def _need_analyst(self, who: Analyst) -> None:
        if who.role != "analyst":
            raise RuleError("Only an analyst can do this.")

    def _next_id(self) -> str:
        return f"R-{1 + max((int(i.removeprefix('R-')) for i in self._s.rules), default=0)}"

    def _add(self, rule: Rule) -> None:
        self._s.rules[rule.id] = rule
        self._repo.save(self._s)

    def _put(self, rule: Rule) -> Rule:
        self._add(rule)
        return rule

    def _version(self, action: str, rule: Rule, who: Analyst, why: str) -> None:
        live = tuple(r for r in self._s.rules.values() if r.status in ("approved", "off"))
        self._s.versions.append(Version(len(self._s.versions) + 1, action, rule.id, who.name, self._clock(), why, live))
        self._repo.save(self._s)


def as_json(rule: Rule) -> dict[str, Any]:
    return {**dataclasses.asdict(rule), "source_analysts": sorted(rule.source_analysts), "approver_ids": list(rule.approver_ids)}
