"""With no Anthropic key the backend still starts and works, using the built-in reader for our made-up documents; with a key it uses the real models."""

import pytest

from checker.intake.anthropic_model import AnthropicModel
from checker.intake.demo_reader import LabelledLineModel
from checker.intake.web import decide_deps_from_env, deps_from_env, rules_deps_from_env
from checker.verification.anthropic_flagger import AnthropicFlagger
from checker.verification.anthropic_proposer import AnthropicProposer
from checker.verification.anthropic_words import AnthropicWords
from checker.verification.heuristic_proposer import HeuristicProposer


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service")


def test_without_a_key_documents_are_read_by_the_built_in_reader_and_no_model_is_used_anywhere(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    deps = deps_from_env()

    assert isinstance(deps.model, LabelledLineModel) and deps.flagger is None and deps.letter_words is None
    assert isinstance(rules_deps_from_env().proposer, HeuristicProposer)
    assert decide_deps_from_env().words() is None


def test_an_empty_key_counts_as_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "  ")

    assert isinstance(deps_from_env().model, LabelledLineModel)


def test_with_a_key_the_real_models_are_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")

    deps = deps_from_env()

    assert isinstance(deps.model, AnthropicModel) and isinstance(deps.flagger, AnthropicFlagger) and isinstance(deps.letter_words, AnthropicWords)
    assert isinstance(rules_deps_from_env().proposer, AnthropicProposer) and isinstance(decide_deps_from_env().words(), AnthropicWords)


def test_with_only_a_gemini_key_every_model_step_uses_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g-test-not-a-real-key")

    deps = deps_from_env()

    assert isinstance(deps.model, AnthropicModel) and isinstance(deps.flagger, AnthropicFlagger) and isinstance(deps.letter_words, AnthropicWords)
    assert isinstance(rules_deps_from_env().proposer, AnthropicProposer) and isinstance(decide_deps_from_env().words(), AnthropicWords)
