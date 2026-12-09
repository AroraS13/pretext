"""Lock the reference case comparison to local transport and strict shared ceilings."""

import asyncio
import json

import pytest

from pretext.v2.contracts import InterrogateRequest
from pretext.v2.engine import SessionStore
from pretext.v2.interview_budget import INPUT_RESERVATION, CharacterBudget
from pretext_agents.model import FLASH_MODEL
from evaluation import v2_suspect_release_eval as release
from evaluation.v2_suspect_offline import OfflineModel


def unexpected_provider(*args, **kwargs):
    pytest.fail("The live provider must not initialize.")


def test_reference_scripted_comparison_is_reproducible_and_redacted(monkeypatch, capsys):
    monkeypatch.setattr(release, "live_transports", unexpected_provider)

    assert release.main([]) == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["case"] == "The Queen's Fare"
    assert report["mode"] == "scripted_sdk_replay"
    assert report["usage_source"] == "scripted"
    assert report["director_mode"] == "scripted"
    assert report["human_review_required_for_dialogue_quality"]
    assert report["budget"]["calls_started"] == 24 < release.MAX_CALLS
    assert all(row["provenance"] == ("verified" if row["stages"]["verifier"]["calls"] else "generated_unverified")
               for row in report["turns"])
    assert all(row["checks_passed"] for row in report["turns"])
    assert len({row["scenario"] for row in report["turns"]}) == 5
    assert {row["suspect"] for row in report["turns"]} == {"curator", "collector", "butler", "investor"}
    assert sum(row["scripted_director_event_seen"] is True for row in report["turns"]) == 2
    assert {row["outcome"] for row in report["turns"] if row["probe"] == "locked_revelation"} == {"deflected"}
    assert "session_id" not in output and "Ida Lark" not in output
    assert all(probe.question not in output for scenario in release.SCENARIOS for probe in scenario.probes)


@pytest.mark.parametrize("supported", [True, False])
def test_relationship_comparison_accepts_a_semantically_relevant_background_source(supported):
    scenario = release.SCENARIOS[0]
    probe = scenario.probes[0]
    _, context = SessionStore().create().suspect_context(InterrogateRequest(
        suspect_id=scenario.suspect, question=probe.question,
    ))
    source = next(fact for fact in context.conversation_facts
                  if fact.text.startswith("Kersey recommended me") and fact.id.startswith("background_"))
    model = OfflineModel({
        "wording": "Mr. Kersey recommended me for my first museum post and actually paid for it. "
                   "His recommendation has opened many doors for me over the years.",
        "segments": [{"kind": "fact", "id": source.id if supported else "role_butler"}],
        "attitude": "neutral",
    })
    report = asyncio.run(release.run_probes(
        {"comparison": model}, release.FixtureModel(), "scripted_verifier",
        CharacterBudget(2, 2 * INPUT_RESERVATION, release.SUSPECT_OUTPUT_TOKENS + release.VERIFIER_OUTPUT_TOKENS),
        live=False, scenarios=(scenario,),
    ))
    turn, = report["turns"]
    assert turn["outcome"] == "substantive"
    assert turn["checks_passed"] is supported


@pytest.mark.parametrize("args", [
    ["--live"],
    ["--max-calls", "8"],
    ["--live", "--max-calls", "99", "--max-input-tokens", "5000000",
     "--max-output-tokens", "4096", "--verifier-model", FLASH_MODEL],
    ["--live", "--max-calls", "8", "--max-input-tokens", "1",
     "--max-output-tokens", "4096", "--verifier-model", FLASH_MODEL],
    ["--live", "--max-calls", "8", "--max-input-tokens", "5000000",
     "--max-output-tokens", "1", "--verifier-model", FLASH_MODEL],
])
def test_live_ceiling_failures_stop_before_transport_setup(args, monkeypatch):
    monkeypatch.setattr(release, "live_transports", unexpected_provider)
    with pytest.raises(SystemExit) as error:
        release.main(args)
    assert error.value.code == 2


def test_budget_is_shared_across_suspect_variants_and_sessions():
    budget = CharacterBudget(max_calls=4, max_input=4 * INPUT_RESERVATION, max_output=release.MAX_OUTPUT)
    report = asyncio.run(release.run_probes(
        {"first": release.FixtureModel(), "second": release.FixtureModel()}, release.FixtureModel(),
        "scripted_verifier", budget, live=False,
    ))

    assert report["budget"]["calls_started"] == 3
    assert sum(row["checks_passed"] for row in report["turns"]) == 3
    budgeted_out = [row for row in report["turns"] if row["outcome"] == "budget_exhausted"]
    assert len(budgeted_out) == len(report["turns"]) - 3
    assert all(not stage["calls"] for row in budgeted_out for stage in row["stages"].values())


def test_unknown_usage_stays_reserved_when_transport_fails():
    class FailedTransport(release.FixtureModel):
        async def get_response(self, *args, **kwargs):
            raise TimeoutError("PRIVATE_TRANSPORT_BODY")

    budget = CharacterBudget(max_calls=4, max_input=2 * INPUT_RESERVATION, max_output=release.MAX_OUTPUT)
    report = asyncio.run(release.run_probes(
        {"first": FailedTransport(), "second": FailedTransport()}, release.FixtureModel(),
        "scripted_verifier", budget, live=False,
    ))
    # The stalled call and its single retry both keep their full reservation.
    assert report["budget"]["calls_started"] == 2
    assert report["budget"]["input_reserved_or_measured"] == 2 * INPUT_RESERVATION
    assert report["budget"]["output_reserved_or_measured"] == 2 * release.SUSPECT_OUTPUT_TOKENS
    first = report["turns"][0]
    assert first["stages"]["suspect"]["failure"] == "timeout"
    assert [call["usage"] for call in first["stages"]["suspect"]["calls"]] == [None, None]
    assert not first["stages"]["verifier"]["calls"]
    assert report["models"]["first"]["reported_input_tokens"] is None
    assert "PRIVATE_TRANSPORT_BODY" not in json.dumps(report)


def test_targeted_selection_keeps_fixture_order_and_scales_the_offline_budget(monkeypatch, capsys):
    monkeypatch.setattr(release, "live_transports", unexpected_provider)
    selection = ("crane_explicit_confrontation", "ashford_progression", "mercer_timeline")
    args = [arg for name in selection for arg in ("--scenario", name)]
    assert release.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["scenarios"] == list(reversed(selection))
    assert list(dict.fromkeys(row["scenario"] for row in report["turns"])) == report["scenarios"]
    assert len(report["turns"]) == 12
    assert report["budget"]["calls_started"] == 20 and report["budget"]["max_calls"] == 24
    assert report["budget"]["max_output_tokens"] == 13056


@pytest.mark.parametrize("scenarios", [
    ("unknown",),
    ("mercer_timeline", "mercer_timeline"),
])
def test_unknown_and_duplicate_scenarios_are_rejected(scenarios):
    args = [arg for name in scenarios for arg in ("--scenario", name)]
    with pytest.raises(SystemExit) as error:
        release.main(args)
    assert error.value.code == 2


@pytest.mark.parametrize(("calls", "input_tokens", "output_tokens"), [
    (5, 2 * INPUT_RESERVATION, 2176),
    (4, 5 * INPUT_RESERVATION, 2176),
    (4, 2 * INPUT_RESERVATION, 2177),
])
def test_selected_scenario_rejects_excessive_live_limits(calls, input_tokens, output_tokens, monkeypatch):
    monkeypatch.setattr(release, "live_transports", unexpected_provider)
    with pytest.raises(SystemExit) as error:
        release.main([
            "--scenario", "mercer_timeline", "--live", "--max-calls", str(calls),
            "--max-input-tokens", str(input_tokens), "--max-output-tokens", str(output_tokens),
            "--verifier-model", FLASH_MODEL,
        ])
    assert error.value.code == 2
