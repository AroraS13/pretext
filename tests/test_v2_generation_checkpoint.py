"""Checkpoint and architect diagnostics using the pinned SDK and mocked Vertex HTTP."""

import asyncio
import json
from pathlib import Path
from random import Random
from time import monotonic

import pytest
from agents import ModelBehaviorError, ModelRefusalError

from alibi.v2.contracts import DialogueSegment, InterrogateRequest, SuspectDecision
from alibi.v2.validation import combination, indexed
from alibi_agents.model import FLASH_LITE_MODEL, FLASH_MODEL
from alibi_agents.v2_generation import MAX_OUTPUT, V2Generator, load_pregenerated, outcome_digest
from alibi_agents.v2_generation_creative import CHARACTER_OBJECTIVE, compile_creative, validate_creative_grounding
from alibi_agents.v2_generation_draft import ArchitectOutputSchema, MysteryDraft
from alibi_agents.v2_generation_templates import LEGACY_SETTING
from alibi_agents.v2_critic import CriticInvestigation, CriticOutputSchema, InvalidCriticVerdict
from alibi_agents.v2_generation_writer import PresentationOverlay, apply_overlay, fact_packets
from alibi.v2.engine import GameSession
from evaluation.generation_fake import ScriptedModel
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, LiveBudget
from evaluation.v2_generation_checkpoint import (
    ARTIFACT_FILE, CHECKPOINT_FILE, CheckpointError, advance, compare_architects, main, private_directory,
)
from evaluation.v2_generation_creative_fixtures import (
    DRAFTS, CreativeModels, MockDetective, mock_fidelity, mock_writer_edits, walkthrough,
)
from evaluation.v2_narrative_fixtures import mock_narrative_verdict, review_steps
from vertex_mock import vertex_http, vertex_reply
from test_v2_generation_vertex import replies_for


def test_normalization_preserves_historical_details_and_compiler_authority():
    raw = DRAFTS[0].model_dump()
    long_fragment = ("A village register records who had access to public wells before the assembly "
                     "began granting paid permits to households with a yard")
    draft = MysteryDraft.model_validate(raw | {
        "title": "  The   Names on the Shuttle. ",
        "public_significance": long_fragment + ".",
        "history": "The workers opened the school in 1897 (after the mill closed).",
        "identifying_detail": "the number 897 engraved beneath two small stars",
    })
    assert draft.title == raw["title"] and draft.public_significance == long_fragment
    assert draft.history.endswith("(after the mill closed)")
    for seed in range(20):
        case = compile_creative(draft, Random(seed))
        clues = indexed(case.evidence)
        assert "1897" in clues["archive_letter"].text
        assert "897" in clues["mount_photo"].text
        assert not {"189", "897"} & {combination(puzzle, clues) for puzzle in case.puzzles}


@pytest.mark.parametrize(("field", "value"), [
    ("title", "An Unrelated Promise"),
    ("recorded_owner", DRAFTS[0].marked_owner),
    ("exposure", "I am worried about the meeting"),
])
def test_architect_rejects_unrelated_or_contradictory_causal_drafts(field, value):
    with pytest.raises(ValueError):
        MysteryDraft.model_validate(DRAFTS[0].model_dump() | {field: value})


def test_legacy_checkpoint_draft_reproduces_without_invented_causal_facts():
    payload = DRAFTS[0].model_dump()
    for field in ("marked_owner", "recorded_owner", "archive_record", "decision_consequence", "culprit_benefit"):
        payload.pop(field)
    for guest in payload["guests"]:
        for field in ("relationship_opinion", "other_relationships", "voice", "public_background"):
            guest.pop(field)
    legacy = MysteryDraft.model_validate(payload)
    with pytest.raises(ModelBehaviorError):
        ArchitectOutputSchema().validate_json(json.dumps(payload))

    case = compile_creative(legacy, Random(12), legacy_checkpoint=True, legacy_grounding=True)
    evidence = indexed(case.evidence)
    assert "ownership mark reads" not in evidence["mount_photo"].text
    assert f"Look for {legacy.disputed_entry}" in evidence["archive_letter"].text


def test_previous_causal_checkpoint_keeps_its_original_dossier_projection():
    payload = DRAFTS[0].model_dump()
    for guest in payload["guests"]:
        for field in ("relationship_opinion", "other_relationships", "voice", "public_background"):
            guest.pop(field)
    previous = MysteryDraft.model_validate(payload)
    case = compile_creative(previous, Random(18), legacy_grounding=False)
    for profile in case.knowledge:
        assert len(profile.speakable_facts) == 4
        assert len(profile.relationships) == 1
        assert profile.objective == CHARACTER_OBJECTIVE


def test_architect_requires_all_dossier_fields_and_complete_relationship_coverage():
    payload = DRAFTS[0].model_dump()
    payload["guests"][0].pop("voice")
    with pytest.raises(ModelBehaviorError):
        ArchitectOutputSchema().validate_json(json.dumps(payload))

    payload = DRAFTS[0].model_dump()
    payload["guests"][0]["other_relationships"][0]["target_id"] = payload["guests"][0]["relationship_to"]
    with pytest.raises(ValueError, match="each of the other three guests"):
        MysteryDraft.model_validate(payload)


@pytest.mark.parametrize("draft", DRAFTS)
def test_generated_dossiers_have_authored_shape_and_keep_private_concerns_private(draft):
    case = compile_creative(draft, Random(26))
    profiles = {profile.suspect_id: profile for profile in case.knowledge}
    guests = {guest.id: guest for guest in draft.guests}
    session = GameSession(case)
    for suspect_id, guest in guests.items():
        profile = profiles[suspect_id]
        all_relationships = " ".join(profile.relationships.values())
        assert 6 <= len(profile.speakable_facts) <= 10
        assert set(profile.relationships) == set(guests) - {suspect_id}
        assert guest.voice in profile.objective
        assert guest.relationship_opinion in all_relationships
        assert all(item.opinion in all_relationships for item in guest.other_relationships)
        assert all(fact in " ".join(item.text for item in profile.speakable_facts)
                   for fact in guest.public_background)
        assert guest.private_concern not in profile.objective
        context = session.suspect_context(InterrogateRequest(suspect_id=suspect_id, question="Who are you?"))[1]
        assert guest.voice in context.objective
        assert guest.private_concern not in context.model_dump_json()
    butler = profiles["butler"]
    investor = profiles["investor"]
    assert butler.relationships["curator"].startswith("I have watched Edwin Saye.")
    assert butler.relationships["investor"].startswith("I have worked with Hugh Kersey.")
    assert investor.relationships["curator"].startswith("I have recommended Edwin Saye.")


def test_creative_grounding_rejects_missing_background_and_open_disclosures():
    from alibi.v2.contracts import Gate, InterrogateRequest
    from alibi_agents.v2_generation_draft import cast

    draft = DRAFTS[0]
    case = compile_creative(draft, Random(36))
    with pytest.raises(ValueError, match="Generated background"):
        validate_creative_grounding(compile_creative(draft, Random(36), legacy_grounding=True), draft)
    profiles = tuple(person.model_copy(update={"claims": tuple(
        claim.model_copy(update={"gates": (Gate(),)}) if claim.id == "parcel_account" else claim
        for claim in person.claims
    )}) for person in case.knowledge)
    with pytest.raises(ValueError, match="discovery prerequisites"):
        validate_creative_grounding(case.model_copy(update={"knowledge": profiles}), draft)

    session = GameSession(case)
    _, rival, observer, _ = cast(draft)
    inquiry = InterrogateRequest(suspect_id=observer, question="Were you at the desk for the call?")
    _, before = session.suspect_context(inquiry, auto_confrontation=True)
    assert not any("signed for the telephone connection" in fact for fact in before.background)
    session.move("study")
    session.inspect("prop_desk_record")
    _, observed = session.suspect_context(inquiry, auto_confrontation=True)
    assert any("signed for the telephone connection" in fact for fact in observed.background)
    assert not any("remain at the hatch through the call" in fact for fact in observed.background)
    assert observed.allowed_claims == ()
    session.move("library")
    session.inspect("prop_parcel_receipt")
    parcel_request = InterrogateRequest(
        suspect_id=rival, question="What was in the parcel?", presented_evidence_ids=["parcel_receipt"],
    )
    revision, _ = session.suspect_context(parcel_request, auto_confrontation=True)
    session.apply_decision(
        parcel_request, SuspectDecision(segments=(DialogueSegment(kind="claim", id="parcel_account"),)), revision,
    )
    _, after_recording = session.suspect_context(inquiry, auto_confrontation=True)
    assert any("remain at the hatch through the call" in fact for fact in after_recording.background)
    _, other = session.suspect_context(inquiry.model_copy(update={"suspect_id": rival}), auto_confrontation=True)
    assert not any("switchboard slip" in fact for fact in other.background)


@pytest.mark.parametrize(("change", "category", "field", "constraint"), [
    (lambda draft: "Output is not JSON", "schema_parsing", "draft", "Return a valid JSON object"),
    (lambda draft: json.dumps(draft | {"history": 1897}), "field_constraint", "history", "Supply a JSON string"),
    (lambda draft: json.dumps(draft | {"archive_record": "z" * 71}), "field_constraint", "archive_record",
     "Use at most 70 characters for this field"),
    (lambda draft: json.dumps(draft | {"history": "z" * 181}), "field_constraint", "history",
     "Use at most 180 characters for this field"),
    (lambda draft: json.dumps(draft | {"history": "It started at 8:30 am"}), "field_constraint", "history",
     "Leave clock times to the compiler"),
    (lambda draft: json.dumps(draft | {"culprit_benefit": "exclusive appraisal rights",
                                      "exposure": "cost me my sole right to appraise the exhibit"}),
     "cross_field_validation", "culprit_benefit,exposure",
     "Repeat the full culprit_benefit text verbatim as a contiguous substring within exposure. "
     "Explain in first person how the comparison would cost the culprit that benefit"),
    (lambda draft: json.dumps(draft | {"guests": draft["guests"][:3]}), "field_constraint", "guests",
     "Supply exactly four guest records"),
    (lambda draft: json.dumps(draft | {"guests": draft["guests"][:1] * 4}), "cross_field_validation", "guests",
     "Use the four distinct guest IDs once each"),
    (lambda draft: json.dumps(draft | {"commercial_item": draft["object_name"]}),
     "cross_field_validation", "object_name,rival_parcel,commercial_item",
     "Use three distinct objects for the exhibit, parcel and transaction"),
    (lambda draft: json.dumps(draft | {"PRIVATE_UNRECOGNIZED_KEY": "PRIVATE_RAW_VALUE"}), "field_constraint", "draft",
     "Remove the unrecognized field from this object"),
])
def test_architect_retry_receives_safe_actionable_diagnostics(change, category, field, constraint):
    premise = DRAFTS[0]
    first = ScriptedModel([change(premise.model_dump())])
    second = ScriptedModel([premise.model_dump_json()])
    models = CreativeModels(critics=[MockDetective(premise)])
    models.queue["generator"] = iter((first, second))

    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated"
    assert run.attempts[0].compilation == "not_run" and run.metrics[0].reason == category
    issue, = run.metrics[0].validation_issues
    assert issue.field == field and issue.constraint == constraint
    retry = json.loads(second.requests[0][1][0]["content"])
    correction, = retry["revision_feedback"]["corrections"]
    assert correction["field"] == field and correction["constraint"] == issue.constraint
    assert "PRIVATE_" not in json.dumps(retry) and "PRIVATE_" not in str(run.metrics)


@pytest.mark.parametrize(("field", "count", "constraint"), [
    ("other_relationships", 1, "Supply exactly two relationship records"),
    ("public_background", 5, "Supply three or four distinct public background facts"),
])
def test_architect_reports_nested_list_limits(field, count, constraint):
    payload = DRAFTS[0].model_dump()
    guest = payload["guests"][0]
    guest[field] = (guest[field] * count)[:count]
    schema = ArchitectOutputSchema()

    with pytest.raises(ModelBehaviorError):
        schema.validate_json(json.dumps(payload))

    issue, = schema.problems
    assert issue.field == f"guests[item 1].{field}"
    assert issue.constraint == constraint


@pytest.mark.parametrize(("failure", "expected"), [
    (ModelRefusalError("PRIVATE_REFUSAL_TEXT"), "model_refusal"),
    ("{", "schema_parsing"),
])
def test_architect_failures_do_not_expose_raw_output(failure, expected):
    outcome, run = asyncio.run(V2Generator(CreativeModels(drafts=[failure, failure])).generate())
    assert outcome.source == "fallback"
    assert [metric.reason for metric in run.metrics] == [expected, expected]
    assert "PRIVATE_REFUSAL_TEXT" not in repr(run) and "PRIVATE_REFUSAL_TEXT" not in outcome.model_dump_json()


def run_stage(directory, stage, *, expected_live=True, budget=None, **kwargs):
    budget = budget or LiveBudget(7, 1_200_000)
    return asyncio.run(advance(directory, stage, budget, monotonic() + 20, live=expected_live, **kwargs))


def private_fixture(tmp_path):
    directory = tmp_path / "private-run"
    directory.mkdir(mode=0o700)
    return directory


def load_payload(directory):
    return json.loads((directory / CHECKPOINT_FILE).read_text())["checkpoint"]


def test_checkpoint_resume_preserves_stages_and_only_exports_after_acceptance(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(36))
    responses.extend(map(vertex_reply, [premise.model_dump_json(), *replies_for(case, premise)]))

    arch = run_stage(directory, "architect", seed=36, budget=LiveBudget(1, 1_200_000))
    assert arch["completed"] == ("architect",)
    assert load_payload(directory)["draft"] == premise.model_dump(mode="json")
    schema = json.loads(requests[0].content)["generationConfig"]["response_json_schema"]
    assert schema["properties"]["history"]["type"] == "string"
    assert not {"minLength", "maxLength", "pattern"} & schema["properties"]["history"].keys()
    assert "culprit" in schema["required"]
    assert "title" not in arch and premise.title not in json.dumps(arch)
    assert run_stage(directory, "architect")["results"] == [] and len(requests) == 1
    with pytest.raises(CheckpointError, match="every stage"):
        run_stage(directory, "export", expected_live=False)
    assert not (directory / ARTIFACT_FILE).exists()

    assert run_stage(directory, "compile", expected_live=False)["completed"][-1] == "compile"
    assert len(requests) == 1
    assert run_stage(directory, "writer")["completed"][-1] == "writer"
    assert run_stage(directory, "verifier")["completed"][-1] == "verifier"
    assert len(requests) == 3
    partial = load_payload(directory)
    assert partial["canonical"] and partial["overlay"] and partial["candidate"] and partial["verification"]
    assert not (directory / ARTIFACT_FILE).exists()
    report = run_stage(directory, "critic", export=True)
    assert report["passed"] and report["exported"]
    assert report["completed"][-1] == "critic"
    assert report["cumulative_usage"]["calls_started"] == len(requests) == 7
    assert report["cumulative_usage"]["input_tokens"] == 91
    assert report["cumulative_usage"]["output_tokens"] == 49
    assert premise.title not in json.dumps(report)
    state = load_payload(directory)
    assert state["version"] == 2
    assert "at The Lorn Estate" in state["canonical"]["briefing"]
    assert [person["name"] for person in state["canonical"]["characters"]] == [
        "Edwin Saye", "Beatrice Vale", "Martin Fenn", "Hugh Kersey",
    ]
    assert len(state["critic"]["batches"]) == 2
    assert state["runs"][0]["model"]["name"] == FLASH_MODEL
    assert {run["phase"]: run["model"]["thinking_level"] for run in state["runs"] if run["model"]} == {
        "architect": "MEDIUM", "writer": "MEDIUM", "verifier": "LOW", "critic": "MEDIUM",
    }
    assert (directory / CHECKPOINT_FILE).stat().st_mode & 0o777 == 0o600
    exported = load_pregenerated(directory / ARTIFACT_FILE)
    assert exported.source == "generated" and exported.case.title == premise.title
    artifact = json.loads((directory / ARTIFACT_FILE).read_text())
    assert artifact["models"]["critic"] == FLASH_MODEL
    assert artifact["model_settings"]["critic"]["thinking_level"] == "MEDIUM"
    assert artifact["model_settings"]["critic"]["max_turns"] == 7
    assert run_stage(directory, "export", expected_live=False)["exported"] and len(requests) == 7


def test_version_one_checkpoint_keeps_original_identity_when_resumed(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    raw = DRAFTS[0].model_dump(mode="json")
    responses.append(vertex_reply(json.dumps(raw)))
    assert run_stage(directory, "architect", seed=36)["passed"]

    # This surname was valid when the original cast was in use.
    raw["historical_person"]["name"] = "Nora Vale"
    raw["guests"][2]["public_background"][0] = "I have worked at Blackwood long enough to remember how the rooms are used."
    payload = load_payload(directory) | {"version": 1, "draft": raw}
    path = directory / CHECKPOINT_FILE
    path.write_text(json.dumps({"checkpoint": payload, "sha256": outcome_digest(payload)}))
    premise = MysteryDraft.model_validate(raw, context={"generation_setting": LEGACY_SETTING})
    canonical = compile_creative(premise, Random(36), setting=LEGACY_SETTING)
    responses.extend(map(vertex_reply, replies_for(canonical, premise)))

    assert run_stage(directory, "resume", export=True)["exported"]
    state = load_payload(directory)
    assert state["version"] == 1
    assert "at Blackwood Manor" in state["canonical"]["briefing"]
    artifact = directory / ARTIFACT_FILE
    original = artifact.read_bytes()
    accepted = load_pregenerated(artifact)
    assert accepted.case.characters[0].name == "Edward Crane"
    assert "Nora Vale" in indexed(accepted.case.evidence)["archive_letter"].text
    assert accepted.trace[-1].event == "review_passed"
    assert artifact.read_bytes() == original and len(requests) == 7


def test_provider_failure_retains_prior_stages_and_usage_on_resume(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(36))
    responses.extend([vertex_reply(premise.model_dump_json()),
                      (400, {"error": {"message": "Unknown parameter. PRIVATE_PAYLOAD", "status": "INVALID_ARGUMENT"}})])
    failed = run_stage(directory, "resume", seed=36, export=True)
    assert failed["passed"] is False and failed["completed"] == ("architect", "compile")
    assert failed["results"][-1]["reason"] == "provider_invalid_parameters"
    assert failed["cumulative_usage"]["input_reserved_or_spent"] == INPUT_TOKEN_RESERVATION + 13
    assert "PRIVATE_PAYLOAD" not in json.dumps(failed)
    assert len(requests) == 2 and not (directory / ARTIFACT_FILE).exists()

    responses.extend(map(vertex_reply, replies_for(case, premise)))
    continued = run_stage(directory, "resume", export=True)
    assert continued["passed"] and continued["exported"]
    assert [entry["phase"] for entry in continued["results"]] == ["writer", "verifier", "critic"]
    assert len(requests) == continued["cumulative_usage"]["calls_started"] == 8


def test_tampering_and_missing_critic_evidence_prevent_replay(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(36))
    responses.extend(map(vertex_reply, [premise.model_dump_json(), *replies_for(case, premise)]))
    assert run_stage(directory, "resume", seed=36)["passed"]
    artifact = directory / CHECKPOINT_FILE
    original = json.loads(artifact.read_text())
    edited = json.loads(artifact.read_text())
    edited["checkpoint"]["candidate"]["briefing"] = "Tampered case"
    artifact.write_text(json.dumps(edited))
    with pytest.raises(CheckpointError, match="integrity"):
        run_stage(directory, "export", expected_live=False)
    edited["sha256"] = outcome_digest(edited["checkpoint"])
    artifact.write_text(json.dumps(edited))
    with pytest.raises(CheckpointError, match="writer overlay"):
        run_stage(directory, "export", expected_live=False)

    original["checkpoint"]["critic"]["batches"] = []
    original["sha256"] = outcome_digest(original["checkpoint"])
    artifact.write_text(json.dumps(original))
    with pytest.raises(CheckpointError, match="detective review"):
        run_stage(directory, "export", expected_live=False)
    assert not (directory / ARTIFACT_FILE).exists() and len(requests) == 7


def test_architect_pair_uses_identical_inputs_and_compiler_checks(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    responses.extend(vertex_reply(draft.model_dump_json()) for draft in DRAFTS)
    report = asyncio.run(compare_architects(directory, LiveBudget(2, 1_200_000), monotonic() + 30))
    assert report["passed"] and len(requests) == 2
    assert requests[0].url.path != requests[1].url.path
    for key in ("contents", "generationConfig"):
        assert json.loads(requests[0].content)[key] == json.loads(requests[1].content)[key]
    for arm, model in (("flash-lite", FLASH_LITE_MODEL), ("flash", FLASH_MODEL)):
        assert report["arms"][arm]["compilation"] and report["arms"][arm]["model"] == model
        assert load_payload(directory / arm)["seed"] == 36
        assert not (directory / arm / ARTIFACT_FILE).exists()


def test_architect_cli_respects_explicit_budgets(vertex_http, tmp_path, monkeypatch, capsys):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    responses.append(vertex_reply(DRAFTS[0].model_dump_json()))
    command = ["v2_generation_checkpoint", "--live", "--stage", "architect", "--checkpoint-dir", str(directory),
               "--deadline", "30", "--max-calls", "1", "--max-tokens"]
    monkeypatch.setattr("sys.argv", [*command, "1000"])
    assert main() == 1
    report = json.loads(capsys.readouterr().out)
    assert report["budget"]["denied"] == 1 and report["completed"] == [] and not requests

    monkeypatch.setattr("sys.argv", [*command, "1056000"])
    assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["completed"] == ["architect"] and len(requests) == 1


def test_checkpoint_paths_require_private_directory(tmp_path):
    public = tmp_path / "shared"
    public.mkdir()
    public.chmod(0o755)
    for path in (public, Path.cwd()):
        with pytest.raises(CheckpointError, match="owner-only checkpoint directory"):
            run_stage(path, "export", expected_live=False)


def test_checkpoint_allows_empty_git_mount_but_rejects_checkout_and_worktree(tmp_path):
    directory = private_fixture(tmp_path)
    marker = tmp_path / ".git"
    marker.mkdir()
    assert private_directory(directory) == directory.resolve()

    head = marker / "HEAD"
    head.write_text("ref: refs/heads/main\n")
    with pytest.raises(CheckpointError, match="outside Git"):
        private_directory(directory)

    head.unlink()
    marker.rmdir()
    marker.write_text("gitdir: /other-checkout/.git/worktrees/example\n")
    with pytest.raises(CheckpointError, match="outside Git"):
        private_directory(directory)


@pytest.mark.parametrize(("briefing_rejected", "legacy", "repair_passes"), [
    (False, False, True),
    (True, True, True),
    (True, False, False),
])
def test_targeted_fidelity_repair(vertex_http, tmp_path, briefing_rejected, legacy, repair_passes):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(36))
    writing, verification, *_ = replies_for(case, premise)
    edits = json.loads(writing)["edits"]
    failed = json.loads(verification)
    rejected_keys = {"evidence:empty_display"}
    if briefing_rejected:
        rejected_keys.add("briefing")
    reason = "Private verifier note about the change in timing."
    for finding in failed["findings"]:
        if finding["key"] in rejected_keys:
            finding.update(issue="altered_fact", reason=reason)
    responses.extend(map(vertex_reply, [premise.model_dump_json(), writing, json.dumps(failed)]))
    initial = run_stage(directory, "resume", seed=36)
    assert initial["completed"] == ("architect", "compile", "writer")
    assert initial["results"][-1]["reason"] == "semantic_rejection"
    assert reason not in json.dumps(initial) and not (directory / ARTIFACT_FILE).exists()
    prior = load_payload(directory)
    assert {item["key"] for item in prior["runs"][-1]["fidelity_findings"]} == rejected_keys
    assert all(item["reason"] == reason for item in prior["runs"][-1]["fidelity_findings"])
    if legacy:
        prior["runs"][-1].pop("fidelity_findings")
        prior.pop("fidelity_repair_used")
        (directory / CHECKPOINT_FILE).write_text(json.dumps({"checkpoint": prior, "sha256": outcome_digest(prior)}))
        responses.append(vertex_reply(json.dumps(failed)))

    retained = [edit for edit in edits if edit["key"] not in rejected_keys]
    if briefing_rejected:
        briefing = {"key": "briefing", "text": case.briefing.replace("Someone stole", "A thief took")}
        retained.append(briefing)
        responses.append(vertex_reply(json.dumps({"edits": [briefing]})))
    review = mock_fidelity(retained)
    if not repair_passes:
        review["findings"][-1].update(issue="omission", reason="A second review found a missing detail.")
    responses.append(vertex_reply(json.dumps(review)))

    repaired = run_stage(directory, "verifier", repair=True, budget=LiveBudget(3, 1_200_000))
    assert repaired["passed"] is repair_passes
    assert reason not in json.dumps(repaired)
    assert len(requests) == 4 + int(legacy) + int(briefing_rejected)
    saved = load_payload(directory)
    assert saved["fidelity_repair_used"] and saved["canonical"] == prior["canonical"]
    assert sorted(saved["overlay"]["edits"], key=lambda edit: edit["key"]) == sorted(retained, key=lambda edit: edit["key"])
    assert saved["candidate"]["evidence"] == prior["canonical"]["evidence"]
    assert saved["candidate"]["knowledge"] == prior["candidate"]["knowledge"]
    assert not (directory / ARTIFACT_FILE).exists()
    verifier_input = json.loads(json.loads(requests[-1].content)["contents"][0]["parts"][-1]["text"])
    assert {item["key"]: item["candidate"] for item in verifier_input["passages"]} == {
        edit["key"]: edit["text"] for edit in retained
    }
    if briefing_rejected:
        writer_input = json.loads(json.loads(requests[-2].content)["contents"][0]["parts"][-1]["text"])
        assert [item["key"] for item in writer_input["packets"]] == ["briefing"]
        assert writer_input["revision_feedback"]["finding"] == {"key": "briefing", "issue": "altered_fact", "reason": reason}
    if not repair_passes:
        with pytest.raises(CheckpointError, match="repair limit"):
            run_stage(directory, "resume", export=True)
        return

    candidate = apply_overlay(case, PresentationOverlay(edits=retained)).case
    survey = json.loads(CriticInvestigation(GameSession(candidate)).opening())
    gold = walkthrough(premise)
    critic_steps = review_steps(gold, survey, mock_narrative_verdict(gold.verdict(), survey))
    responses.extend(map(vertex_reply, critic_steps))
    assert run_stage(directory, "resume", export=True)["exported"]
    assert load_pregenerated(directory / ARTIFACT_FILE).case.briefing == candidate.briefing


def test_checkpoint_rejects_out_of_order_stages_before_any_requests(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, _ = vertex_http
    with pytest.raises(CheckpointError, match="next pending stage"):
        run_stage(directory, "critic")
    with pytest.raises(CheckpointError, match="every stage"):
        run_stage(directory, "architect", export=True)
    assert not requests and not (directory / CHECKPOINT_FILE).exists()



@pytest.mark.parametrize(("previous_failure", "fidelity_passes"), [
    ("overlay_missing_evidence", True), ("overlay_quotes_changed", True), ("overlay_quotes_changed", False),
])
def test_compiled_legacy_checkpoint_resumes_both_writer_failures(vertex_http, tmp_path, previous_failure, fidelity_passes):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    premise = DRAFTS[0]
    responses.append(vertex_reply(premise.model_dump_json()))
    assert run_stage(directory, "architect", seed=36, architect_model=FLASH_MODEL)["passed"]
    assert run_stage(directory, "compile", expected_live=False)["passed"]

    path = directory / CHECKPOINT_FILE
    payload = load_payload(directory)
    old_writer = payload["runs"][0]["metric"].copy()
    old_writer.pop("writer_edits", None)
    old_writer.update(stage="writer", status="rejected", reason=previous_failure)
    payload["runs"][0]["metric"].pop("writer_edits", None)
    payload["runs"].append(payload["runs"][0] | {
        "phase": "writer", "status": "rejected", "reason": previous_failure, "metric": old_writer,
    })
    path.write_text(json.dumps({"checkpoint": payload, "sha256": outcome_digest(payload)}))

    case = compile_creative(premise, Random(36))
    briefing = mock_writer_edits([packet.model_dump() for packet in fact_packets(case)])[0]
    edits = [briefing]
    photo = indexed(case.evidence)["mount_photo"]
    if previous_failure == "overlay_quotes_changed":
        edits.append({"key": "evidence:mount_photo", "text": photo.text.replace("First bell", "Second bell")})
    candidate = case.model_copy(update={"briefing": briefing["text"]})
    gold = walkthrough(premise)
    survey = json.loads(CriticInvestigation(GameSession(candidate)).opening())
    critic_steps = review_steps(gold, survey, mock_narrative_verdict(gold.verdict(), survey))
    verdict = mock_fidelity([briefing], issue=None if fidelity_passes else "premature_disclosure")
    responses.extend(map(vertex_reply, [
        json.dumps({"edits": edits}), json.dumps(verdict), *(critic_steps if fidelity_passes else ()),
    ]))

    report = run_stage(directory, "resume", export=True)
    assert report["passed"] is fidelity_passes and report["exported"] is fidelity_passes
    expected_discards = {"quotes_changed": 1} if len(edits) == 2 else {}
    assert report["results"][0]["metric"]["writer_edits"] == {
        "accepted": 1, "discarded": len(edits) - 1, "reasons": expected_discards,
    }
    assert len(requests) == (7 if fidelity_passes else 3)
    assert load_payload(directory)["overlay"]["edits"] == [briefing]
    writer, verifier = [json.loads(request.content) for request in requests[1:3]]
    writer_input, verifier_input = [json.loads(body["contents"][0]["parts"][-1]["text"])
                                    for body in (writer, verifier)]
    assert writer_input["revision_feedback"] is None
    assert "evidence:mount_photo" not in {packet["key"] for packet in writer_input["packets"]}
    assert [passage["key"] for passage in verifier_input["passages"]] == ["briefing"]
    if not fidelity_passes:
        assert report["results"][-1]["reason"] == "semantic_rejection"
        assert not (directory / ARTIFACT_FILE).exists()
        return
    critic = json.loads(requests[3].content)
    critic_input = json.loads(critic["contents"][0]["parts"][-1]["text"])
    assert next(item["text"] for item in critic_input["evidence"] if item["id"] == photo.id) == photo.text
    assert indexed(load_pregenerated(directory / ARTIFACT_FILE).case.evidence)[photo.id].text == photo.text


def test_legacy_written_checkpoint_can_keep_a_reviewable_exact_quote(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    premise = DRAFTS[0]
    responses = vertex_http[2]
    responses.append(vertex_reply(premise.model_dump_json()))
    assert run_stage(directory, "architect", seed=36)["passed"]
    case = compile_creative(premise, Random(36))
    writing = replies_for(case, premise)[0]
    responses.append(vertex_reply(writing))
    assert run_stage(directory, "resume", budget=LiveBudget(1, 1_200_000))["completed"][-1] == "writer"
    path = directory / CHECKPOINT_FILE
    payload = load_payload(directory)
    photo = indexed(case.evidence)["mount_photo"]
    quoted_edit = {"key": "evidence:mount_photo", "text": photo.text.replace("You can make out", "You can see")}
    existing = payload["overlay"]["edits"]
    legacy = PresentationOverlay(edits=[*existing, quoted_edit])
    compiled = case.model_copy(update={"id": payload["canonical"]["id"]})
    payload["overlay"] = legacy.model_dump(mode="json")
    payload["candidate"] = apply_overlay(compiled, legacy, legacy=True).case.model_dump(mode="json")
    next(run for run in payload["runs"] if run["phase"] == "writer")["metric"].pop("writer_edits")
    path.write_text(json.dumps({"checkpoint": payload, "sha256": outcome_digest(payload)}))
    assert run_stage(directory, "writer")["results"] == []
    assert not (directory / ARTIFACT_FILE).exists()


def verified_checkpoint(directory, responses, premise=DRAFTS[0]):
    case = compile_creative(premise, Random(36))
    writing, verification, *critic = replies_for(case, premise)
    responses.extend(map(vertex_reply, [premise.model_dump_json(), writing, verification]))
    assert run_stage(directory, "architect", seed=36)["passed"]
    assert run_stage(directory, "compile", expected_live=False)["passed"]
    assert run_stage(directory, "writer")["passed"]
    assert run_stage(directory, "verifier")["passed"]
    return critic


@pytest.mark.parametrize(("retry_valid", "legacy_diagnostics"), [(True, False), (False, False), (True, True)])
def test_critic_exhausts_investigation_then_retries_verdict_only(vertex_http, tmp_path, retry_valid, legacy_diagnostics):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    first, second, _, verdict = verified_checkpoint(directory, responses)
    path = directory / CHECKPOINT_FILE
    old = load_payload(directory)
    old.pop("critic_investigation")
    old.pop("critic_verdict_retry_used")
    old["runs"][-1]["metric"].pop("critic_stop")
    path.write_text(json.dumps({"checkpoint": old, "sha256": outcome_digest(old)}))
    empty = ("investigate", {"locks": [], "interviews": []})
    invalid = json.loads(verdict)
    invalid["who"]["deduction"] = "private_marker" * 40
    invalid["how"]["private_marker"] = "unrecognized field"
    responses.extend(map(vertex_reply, [first, second, *([empty] * 4), json.dumps(invalid)]))

    failed = run_stage(directory, "critic", budget=LiveBudget(7, 1_200_000))
    assert not failed["passed"] and not (directory / ARTIFACT_FILE).exists()
    assert failed["results"][-1]["reason"] == "critic_invalid_verdict"
    assert failed["results"][-1]["metric"]["critic_stop"] == "investigation_turn_limit"
    assert failed["results"][-1]["metric"]["requests"] == 7
    metadata = failed["results"][-1]["metric"]
    assert metadata["critic_verdict_output_tokens"] == 7 and metadata["critic_verdict_output_limit"] == MAX_OUTPUT["critic"]
    assert metadata["validation_issues"] == [
        {"category": "field_constraint", "field": "who.deduction",
         "constraint": "Use at most 500 characters after trimming"},
        {"category": "field_constraint", "field": "how",
         "constraint": "Remove unrecognized fields from this object"},
    ]
    assert "private_marker" not in json.dumps(failed)
    checkpoint = load_payload(directory)
    assert len(checkpoint["critic_investigation"]["batches"]) == 6 and checkpoint["critic"] is None
    assert "objection_account" in checkpoint["critic_investigation"]["verdict_input"]
    assert "critic_investigation" not in json.dumps(failed)

    terminal = json.loads(requests[-1].content)
    assert "tools" not in terminal
    final_prompt = json.loads(terminal["contents"][0]["parts"][-1]["text"])
    assert len(final_prompt["transcript"]) == 6
    assert "objection_account" in json.dumps(final_prompt)
    corrections = metadata["validation_issues"]
    if legacy_diagnostics:
        checkpoint["runs"][-1]["metric"]["validation_issues"] = []
        path.write_text(json.dumps({"checkpoint": checkpoint, "sha256": outcome_digest(checkpoint)}))
        corrections = [{"category": "invalid_output", "field": "verdict",
                        "constraint": "Return issue, theory, who, how and why using the saved investigation"}]
    if not retry_valid:
        verdict = json.dumps(json.loads(verdict) | {"who": None})
    responses.append(vertex_reply(verdict))
    retried = run_stage(directory, "critic", budget=LiveBudget(1, 1_200_000), export=True)
    assert retried["passed"] is retry_valid
    assert len(requests) == 11
    last = json.loads(requests[-1].content)
    assert "tools" not in last
    correction_prompt = json.loads(last["contents"][0]["parts"][-1]["text"])
    assert correction_prompt.pop("verdict_correction") == corrections
    assert correction_prompt == final_prompt and "private_marker" not in json.dumps(last)
    assert retried["results"][-1]["metric"]["critic_stop"] == "saved_investigation"
    if retry_valid:
        assert load_pregenerated(directory / ARTIFACT_FILE).source == "generated"
    else:
        assert retried["results"][-1]["reason"] == "unsupported_proof"
        assert retried["results"][-1]["metric"]["validation_issues"][0]["field"] == "who"
        assert not (directory / ARTIFACT_FILE).exists()
        with pytest.raises(CheckpointError, match="used its verdict retry"):
            run_stage(directory, "critic")


def test_critic_ignores_malformed_editorial_data_but_enforces_proof_fields():
    premise = DRAFTS[0]
    *_, verdict = replies_for(compile_creative(premise, Random(36)), premise)
    invalid = json.loads(verdict)
    invalid["narrative"] = {"notes": [{"excerpt": "Unanchored quote", "revision": ["invalid"]}]}
    schema = CriticOutputSchema()
    assert schema.validate_json(json.dumps(invalid)).model_dump() == json.loads(verdict)
    invalid["why"]["citations"] = []
    with pytest.raises(InvalidCriticVerdict):
        schema.validate_json(json.dumps(invalid))
    issue, = schema.problems
    assert (issue.field, issue.constraint) == ("why.citations", "Supply 1–9 distinct citation IDs per finding")


@pytest.mark.parametrize("valid_proof", [True, False])
def test_exhausted_legacy_checkpoint_gets_one_fresh_bounded_investigation(vertex_http, tmp_path, valid_proof):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    first, second, ready, verdict = verified_checkpoint(directory, responses)
    responses.extend(map(vertex_reply, [first, second, ready, "invalid verdict"]))
    assert not run_stage(directory, "critic")["passed"]
    previous = load_payload(directory)
    previous.pop("critic_contract_version")
    previous["critic_verdict_retry_used"] = True
    path = directory / CHECKPOINT_FILE
    path.write_text(json.dumps({"checkpoint": previous, "sha256": outcome_digest(previous)}))
    denied = run_stage(directory, "critic", budget=LiveBudget(0, 1_200_000))
    assert denied["results"][0]["reason"] == "budget_exhausted"
    assert load_payload(directory)["critic_contract_version"] == 1

    count = len(requests)
    if not valid_proof:
        verdict = json.dumps(json.loads(verdict) | {"how": None})
    responses.extend(map(vertex_reply, [first, second, ready, verdict]))
    review = run_stage(directory, "critic", export=True)

    assert review["passed"] is valid_proof and review["exported"] is valid_proof
    assert len(requests) == count + 4
    initial = json.loads(requests[count].content)
    assert initial["tools"] and "verdict_correction" not in json.dumps(initial)
    assert "tools" not in json.loads(requests[-1].content)
    current = load_payload(directory)
    assert current["critic_contract_version"] == 2
    assert all(current[key] == previous[key] for key in ("draft", "canonical", "overlay", "candidate", "verification"))
    if not valid_proof:
        assert review["results"][-1]["metric"]["validation_issues"][0]["field"] == "how"
        with pytest.raises(CheckpointError, match="ended without an accepted filing"):
            run_stage(directory, "critic")


@pytest.mark.parametrize(("failed_field", "corrected"), [
    ("who", "valid"), ("how.deduction", "valid"), ("who", "invalid"), ("how.deduction", "unsupported"),
])
def test_generator_corrects_final_verdict_without_rewriting_or_reinvestigating(failed_field, corrected):
    premise = DRAFTS[0]
    _, _, *investigation, verdict = replies_for(compile_creative(premise, Random(36)), premise)
    original = json.loads(verdict)
    if failed_field == "who":
        original.pop("who")
    else:
        original["how"]["deduction"] = ["PRIVATE_VALUE"]
    first = ScriptedModel([*investigation, json.dumps(original)])
    corrected_verdict = verdict if corrected == "valid" else (
        "unparseable" if corrected == "invalid" else json.dumps(json.loads(verdict) | {"why": None})
    )
    second = ScriptedModel([corrected_verdict])
    models = CreativeModels(drafts=[premise], critics=[first, second])

    outcome, run = asyncio.run(V2Generator(models, rng=Random(36)).generate())

    assert models.calls == ["generator", "writer", "verifier", "critic", "critic"]
    rejected, retry = run.metrics[-2:]
    assert rejected.reason == "critic_invalid_verdict" and rejected.requests == len(investigation) + 1
    assert [issue.field for issue in rejected.validation_issues] == [failed_field]
    assert len(second.requests) == 1 and not second.requests[0][2] and retry.requests == 1
    assert retry.critic_stop == "saved_investigation"
    prompt = json.loads(second.requests[0][1][0]["content"])
    assert [issue["field"] for issue in prompt.pop("verdict_correction")] == [failed_field]
    assert prompt == json.loads(first.requests[-1][1][0]["content"])
    assert "PRIVATE_VALUE" not in repr(run)
    assert outcome.source == ("generated" if corrected == "valid" else "fallback")
    assert retry.reason == {"valid": None, "invalid": "critic_invalid_verdict", "unsupported": "unsupported_proof"}[corrected]


def test_malformed_investigation_arguments_are_redacted(vertex_http, tmp_path):
    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    verified_checkpoint(directory, responses)
    secret = "PRIVATE_TOOL_ARGUMENT"
    responses.append(vertex_reply(("investigate", {"locks": [{"puzzle_id": "wrong", "code": secret}], "interviews": []})))
    failed = run_stage(directory, "critic")
    assert failed["results"][-1]["reason"] == "critic_tool_arguments"
    assert len(requests) == 4
    assert load_payload(directory)["critic_investigation"] is None
    assert secret not in json.dumps(failed)


def test_private_preview_uses_verified_candidate_without_export(vertex_http, tmp_path):
    from fastapi.testclient import TestClient
    from evaluation.v2_generation_playtest import preview_app

    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    with pytest.raises(CheckpointError, match="factually verified"):
        asyncio.run(preview_app(directory))
    verified_checkpoint(directory, responses)
    previous = (directory / CHECKPOINT_FILE).read_bytes()
    app = asyncio.run(preview_app(directory))
    client = TestClient(app, base_url="http://127.0.0.1")
    page = client.get("/")
    assert "Unvalidated developer playtest" in page.text
    assert "Unvalidated candidate" in page.text
    assert '<option value="offline/developer-preview">Unvalidated candidate · Scripted witnesses</option>' in page.text
    assert client.get("/", headers={"host": "other.example"}).status_code == 400
    opened = client.post("/api/v2/sessions/offline/developer-preview").json()
    assert opened["title"].startswith("UNVALIDATED")
    assert opened["case_id"].startswith("preview_")
    assert opened["source"] != "generated" and opened["interview_mode"] == "scripted"
    assert opened["result"] is None and opened["evidence"] == []
    assert opened["briefing"] == load_payload(directory)["candidate"]["briefing"]
    assert opened["trace"] == [] and "reconstruction" not in opened
    assert client.post("/api/v2/sessions/generated").json()["source"] == "fallback"
    with pytest.raises(CheckpointError, match="passing checkpoint"):
        run_stage(directory, "export", expected_live=False)
    assert len(requests) == 3 and (directory / CHECKPOINT_FILE).read_bytes() == previous
    assert not (directory / ARTIFACT_FILE).exists()


@pytest.mark.parametrize("legacy_grounding", [False, True])
def test_private_preview_live_characters_use_production_vertex_adapters(vertex_http, tmp_path, caplog, legacy_grounding):
    from fastapi.testclient import TestClient
    from evaluation.v2_generation_playtest import preview_app

    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    verified_checkpoint(directory, responses)
    if legacy_grounding:
        payload = load_payload(directory)
        legacy = compile_creative(DRAFTS[0], Random(36), legacy_grounding=True)
        objectives = {person.suspect_id: person.objective for person in legacy.knowledge}
        for case in (payload["canonical"], payload["candidate"]):
            for person in case["knowledge"]:
                person["speakable_facts"] = []
                person["objective"] = objectives[person["suspect_id"]]
        (directory / CHECKPOINT_FILE).write_text(json.dumps({"checkpoint": payload, "sha256": outcome_digest(payload)}))
    previous = {path.name: path.read_bytes() for path in directory.iterdir()}
    candidate = load_payload(directory)["candidate"]
    profile = next(item for item in candidate["knowledge"]
                   if any(claim["id"] == "parcel_account" for claim in item["claims"]))
    parcel = next(claim for claim in profile["claims"] if claim["id"] == "parcel_account")
    caplog.set_level("INFO", logger="alibi_agents.v2_suspect_runtime")
    caplog.set_level("INFO", logger="alibi.v2.routes")

    app = asyncio.run(preview_app(directory, live_characters=True))
    client = TestClient(app, base_url="http://127.0.0.1")
    page = client.get("/")
    assert "Unvalidated candidate · Live characters" in page.text
    assert '<option value="offline/developer-preview">Unvalidated candidate · Live characters</option>' in page.text
    assert "AI-generated mystery" not in page.text
    assert client.get("/", headers={"host": "other.example"}).status_code == 400
    opening = client.post("/api/v2/sessions/offline/developer-preview").json()
    assert opening["title"].startswith("UNVALIDATED") and opening["briefing"] == candidate["briefing"]
    assert opening["interview_mode"] == opening["director_mode"] == "agent"
    assert len(requests) == 3
    base = f"/api/v2/sessions/{opening['session_id']}"

    def post(action, body):
        return client.post(f"{base}/{action}", json=body)

    def packet(request):
        return json.loads(json.loads(request.content)["contents"][-1]["parts"][-1]["text"])

    quotes = {
        "curator": "I keep the records for the committee.",
        "collector": "I represent the proposed donors.",
        "butler": "I arranged for the records to be brought out.",
        "investor": "I speak for the committee that must sign the agreement.",
    }
    for person in opening["characters"]:
        responses.extend(vertex_reply(json.dumps(value)) for value in (
            {"wording": quotes[person["id"]], "segments": [{"kind": "fact", "id": "background_1"}],
             "attitude": "neutral"},
            {"expressed_claim_ids": [], "rejection": None},
        ))
        reply = post("interrogate", {"suspect_id": person["id"], "question": "What brings you to The Lorn Estate?"})
        assert reply.status_code == 200 and reply.json()["turn"]["claim_ids"] == []
        suspect_packet, review_packet = map(packet, requests[-2:])
        assert 0 < requests[-2].extensions["timeout"]["read"] <= 11
        assert 0 < requests[-1].extensions["timeout"]["read"] <= 7
        assert len(suspect_packet["background"]) == 6
        assert f"I am the {person['role'].lower()} at The Lorn Estate." in review_packet["background"]
        assert suspect_packet["background"] == review_packet["background"]
        assert "decide who will run the new weaving school" in " ".join(suspect_packet["background"])
        assert profile["concern"] not in json.dumps(suspect_packet)
        assert suspect_packet["history"] == [] and review_packet["selected_claims"] == []
        assert [fact["id"] for fact in review_packet["selected_facts"]] == ["background_1"]
        assert not {"crime", "ledger", "concern"}.intersection(suspect_packet)

    question = {"suspect_id": profile["suspect_id"], "question": "What did you bring to the delivery hatch?"}
    accepted = {"wording": parcel["text"], "segments": [{"kind": "claim", "id": parcel["id"]}],
                "attitude": "neutral"}
    responses.append(vertex_reply(json.dumps(accepted)))
    baseline = client.get(base).json()
    premature = post("interrogate", question)
    assert premature.status_code == 502 and "authored_reply" not in premature.json()
    assert client.get(base).json() == baseline
    early = packet(requests[-1])
    assert early["allowed_claims"] == [] and parcel["text"] not in json.dumps(early)

    for prop in ("empty_display", "mount_photo", "recorder_index"):
        assert post("inspect", {"object_id": f"prop_{prop}"}).status_code == 200
    assert post("move", {"room_id": "library"}).status_code == 200
    responses.append(vertex_reply('{"option_id":"inventory_challenge"}'))
    inspected = post("inspect", {"object_id": "prop_parcel_receipt"})
    assert inspected.status_code == 200 and inspected.json()["events"][0]["id"] == "inventory_challenge"
    assert len(requests) == 13
    assert "stage=director status=completed" in caplog.text

    private_failure = "PRIVATE_INVALID_INTERVIEW_WORDING"
    rejected = {"wording": private_failure, "segments": [], "attitude": "neutral"}
    responses.extend(vertex_reply(json.dumps(value)) for value in (
        rejected, {"expressed_claim_ids": [], "rejection": "unsupported_assertion"},
        accepted, {"expressed_claim_ids": [parcel["id"]], "rejection": None},
    ))
    recovered = post("interrogate", question)
    assert recovered.status_code == 200
    turn = recovered.json()["turn"]
    assert turn["provenance"] == "deterministic_recovery" and turn["reply"] == parcel["text"]
    assert turn["claim_ids"] == [parcel["id"]]
    assert private_failure not in recovered.text + caplog.text
    assert "outcome=deterministic_recovery rejection=unsupported_assertion" in caplog.text
    suspect_context = packet(requests[-2])
    allowed, = suspect_context["allowed_claims"]
    assert allowed["id"] == parcel["id"] and allowed["available_from_casebook"]
    assert suspect_context["presented_evidence"] == []
    retried = post("interrogate", question | {"presented_evidence_ids": ["parcel_receipt"]})
    assert retried.status_code == 200 and retried.json()["turn"]["claim_ids"] == [parcel["id"]]
    assert retried.json()["turn"]["provenance"] == "verified"
    assert len(retried.json()["view"]["claims"]) == 1
    assert "stage=suspect status=completed" in caplog.text and "stage=verifier status=completed" in caplog.text
    assert "input_tokens=13 output_tokens=7" in caplog.text
    assert len(requests) == 17 and not responses
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == previous


def test_ledger_playtest_questions_use_facts_and_gated_canonical_testimony(vertex_http, tmp_path):
    from fastapi.testclient import TestClient
    from evaluation.v2_generation_playtest import preview_app

    directory = private_fixture(tmp_path)
    requests, _, responses = vertex_http
    # The Ledger cast has Saye as the parcel witness and Fenn as the photographer.
    premise = DRAFTS[0].model_copy(update={"culprit": "investor"})
    verified_checkpoint(directory, responses, premise)
    saved = (directory / CHECKPOINT_FILE).read_bytes()
    case = load_payload(directory)["candidate"]
    profiles = {profile["suspect_id"]: profile for profile in case["knowledge"]}
    claims = {claim["id"]: claim["text"] for profile in profiles.values() for claim in profile["claims"]}
    client = TestClient(asyncio.run(preview_app(directory, live_characters=True)), base_url="http://127.0.0.1")
    opening = client.post("/api/v2/sessions/offline/developer-preview").json()
    base = f"/api/v2/sessions/{opening['session_id']}"

    def ask(who, question, wording, *, segment=None, rejection=None, evidence=()):
        segments = [{"kind": segment[0], "id": segment[1]}] if segment else []
        expressed = [segment[1]] if segment and segment[0] == "claim" and not rejection else []
        responses.extend(vertex_reply(json.dumps(value)) for value in (
            {"wording": wording, "segments": segments, "attitude": "neutral"},
            {"expressed_claim_ids": expressed, "rejection": rejection},
        ))
        count = len(requests)
        response = client.post(base + "/interrogate", json={"suspect_id": who, "question": question,
                                                            "presented_evidence_ids": evidence})
        assert response.status_code == 200, response.text
        assert len(requests) == count + 2 and not responses
        return response.json()

    def deflect(who):
        return next(phrase["text"] for phrase in profiles[who]["phrases"] if phrase["id"] == "deflect")

    role_question = "What brings you to The Lorn Estate tonight, and what are you responsible for?"
    saye = ask("curator", role_question, "I keep the records for the committee.", segment=("fact", "background_1"))
    assert saye["turn"]["provenance"] == "verified" and saye["view"]["claims"] == []
    fenn = ask("butler", role_question, "I arranged for the records to be brought out.",
                segment=("fact", "background_1"))
    assert fenn["turn"]["provenance"] == "verified" and fenn["view"]["claims"] == []

    for _ in range(2):
        wrong = ask("curator", "Were you with Kersey in the kitchen at the second bell?",
                    "Yes, I was with Kersey in the kitchen.", rejection="unsupported_assertion")
        assert wrong["turn"]["provenance"] == "deterministic_recovery" and wrong["turn"]["reply"] == deflect("curator")
        assert wrong["view"]["claims"] == []

    parcel_question = "What did you bring to the library hatch?"
    photo_question = "Did you personally take the photograph?"
    for who, question in (("curator", parcel_question), ("butler", photo_question)):
        early = ask(who, question, deflect(who), segment=("phrase", "deflect"))
        assert early["turn"]["reply"] == deflect(who) and early["view"]["claims"] == []

    kersey = ask("butler", "What do you make of Kersey?", "I’d rather discuss something I can put on the record.")
    assert kersey["turn"]["reply"] == profiles["butler"]["relationships"]["investor"]
    assert kersey["turn"]["provenance"] == "deterministic_recovery" and kersey["view"]["claims"] == []
    relationship = ask("butler", "What do you think of Beatrice Vale?", deflect("butler"),
                       segment=("phrase", "deflect"))
    assert relationship["turn"]["reply"] == profiles["butler"]["relationships"]["collector"]
    assert relationship["view"]["claims"] == []

    # The rejected model’s fact selection cannot determine recovery relevance.
    fact = ask("butler", "And your duties?", "I manage the private auction.", segment=("fact", "background_1"),
               rejection="unsupported_assertion")
    assert fact["turn"]["reply"] == deflect("butler")
    assert fact["turn"]["provenance"] == "deterministic_recovery" and fact["view"]["claims"] == []

    assert client.post(base + "/inspect", json={"object_id": "prop_mount_photo"}).status_code == 200
    assert client.post(base + "/move", json={"room_id": "library"}).status_code == 200
    assert client.post(base + "/inspect", json={"object_id": "prop_parcel_receipt"}).status_code == 200
    unrelated = ask("curator", "Did you bring a parcel to the hatch? Who is Kersey?", deflect("curator"),
                    segment=("phrase", "deflect"))
    assert unrelated["view"]["claims"] == []

    automatic = ask("curator", parcel_question, deflect("curator"), segment=("phrase", "deflect"))
    assert automatic["turn"]["reply"] == claims["parcel_account"]
    assert automatic["turn"]["claim_ids"] == ["parcel_account"]
    assert automatic["turn"]["provenance"] == "deterministic_recovery"
    explicit = ask("curator", parcel_question, claims["parcel_account"], segment=("claim", "parcel_account"),
                   evidence=["parcel_receipt"])
    assert explicit["turn"]["provenance"] == "verified" and len(explicit["view"]["claims"]) == 1

    photo = ask("butler", photo_question, deflect("butler"), segment=("phrase", "deflect"))
    assert photo["turn"]["reply"] == claims["mount_account"] and photo["turn"]["claim_ids"] == ["mount_account"]
    assert photo["turn"]["provenance"] == "deterministic_recovery"
    assert [claim["id"] for claim in photo["view"]["claims"]] == ["parcel_account", "mount_account"]

    assert client.post(base + "/inspect", json={"object_id": "prop_inventory_card"}).status_code == 200
    assert client.post(base + "/move", json={"room_id": "study"}).status_code == 200
    assert client.post(base + "/inspect", json={"object_id": "prop_safe_index"}).status_code == 200
    stored = compile_creative(premise, Random(36))
    safe = next(puzzle for puzzle in stored.puzzles if puzzle.id == "study_safe")
    assert client.post(base + "/unlock", json={"puzzle_id": safe.id,
                                              "code": combination(safe, indexed(stored.evidence))}).status_code == 200
    assert client.post(base + "/inspect", json={"object_id": "prop_archive_letter"}).status_code == 200
    still_unrelated = ask("butler", "What do you make of Kersey?", deflect("butler"), segment=("phrase", "deflect"))
    assert still_unrelated["turn"]["reply"] == profiles["butler"]["relationships"]["investor"]
    assert "objection_account" not in {claim["id"] for claim in still_unrelated["view"]["claims"]}
    assert (directory / CHECKPOINT_FILE).read_bytes() == saved
