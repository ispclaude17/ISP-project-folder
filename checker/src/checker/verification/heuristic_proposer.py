"""Used when there is no model key: proposes the shorter fragment as an abbreviation of the longer. A person still decides."""

from .lifecycle import ProposalRequest, ProposedRule


class HeuristicProposer:
    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        find, replace = sorted((request.a, request.b), key=len)
        return ProposedRule("spelling_variant" if " " in find else "abbreviation", find, replace)
