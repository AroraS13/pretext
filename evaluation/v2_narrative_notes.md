# V2 narrative review and cold-play acceptance

## Editorial rubric

| Criterion | Look for | Ask for a revision when |
|---|---|---|
| Opening and setting | A clear crime, a personal reason to care, urgency, and details that make this mystery belong at the Lorn Estate. | The briefing reads like an inventory or the manor could be replaced with any building. |
| People and motives | Recognizable voices, relationships and secrets. Credible reasons to doubt several people, including innocent people with something to hide. | Motives feel assigned, voices sound interchangeable, or an innocent person's behavior has no grounded explanation. |
| Prose and artifacts | Natural sentences, connected paragraphs, and enough context to read each discovery. Letters sound personal, receipts make transactions easy to scan, and photographs, clippings and physical observations fit their medium. | Jargon or fragments make the reader reassemble basic meaning. A terse, clear receipt can be a strength. |
| Investigation and revelations | Discoveries raise specific questions. History bears on the present crime. Testimony and physical evidence together change a plausible theory. | The past reads as trivia, the player has no next question, or an important revelation arrives without setup. |
| Fairness and order | Several plausible theories survive until corroboration. The player makes the deduction. Clues carry enough context when found in different permitted orders. | An early line eliminates rivals, the story supplies a deduction, or a clue makes sense only after optional reading elsewhere. |
| Causality | The exhibit and archive identify the same artifact and establish a conflicting ownership entry. A transaction record shows what the discrepancy changes and what the culprit stands to lose. | A link conflicts with the records, is missing, or depends on testimony alone. |

An optional editorial review can return one grounded note per row. Each note includes a verbatim excerpt, its public reference and an effect on the player. A weakness also needs a concrete revision that preserves facts and gates. The advisory rubric uses `strength`, `polish` and `blocking` to communicate editorial priority. Its anchors can be checked against the recorded player view. The causality note cites a discovered record. [Offline examples](v2_narrative_fixtures.py)

## Acceptance and editorial review

- **Logical solvability.** The compiler and engine validate reachability, ambiguity before testimony and unique proof. The detective files who, how and why from a fresh player-scoped session. The harness checks the theory against private truth and verifies admissible support for each finding and a complete proof path. The filing must account for the documentary ownership conflict and its consequence.
- **Factual fidelity.** The verifier audits the draft and compares retained writer edits to their authorized sources. An ambiguous or rejected finding blocks the rewrite. The factual audit also runs when the writer keeps all compiler wording.
- **Editorial quality.** Prose, atmosphere, character depth and revision suggestions are advisory. The mandatory critic files a proof-only verdict. Keep any optional editorial notes in private evaluation material.

## Writer integration

Use the frozen, validated case as the authority. Resolve a writer's typed text edits by stable slot on the server. Reject unknown or duplicated slots before creating a separate candidate. The current fidelity allowlist permits changes to title, briefing, personal alibi, room descriptions, introductions and non-puzzle evidence/statement prose. It freezes identity and option labels, object locations, ledger, relationships, motives, provenance, puzzle hints, marks, index and digit-source text, testimony gates and supersession, event disclosures, hypothesis rules, proof and reconstruction. Changes to the allowlist require a deliberate review with the writer owner.

`assess_fidelity(authoritative, candidate, verifier)` rejects structural changes and literal lock codes in new text before the verifier runs. For a changed, structurally valid candidate, the injected verifier receives only changed `{key, source, candidate}` pairs. Supply `FIDELITY_INSTRUCTIONS` and `FidelityVerdict` to the verifier adapter. The source for each row is the canonical text authorized for that slot. Keep other evidence, private profiles, ledger, proof and solution outside this payload. The verifier checks every assertion, material omission and stronger implication, including changed times, uncertainty or attribution, invented physical details, early disclosures and conclusions that remove the player's ability to reason. The harness requires exactly one valid finding per changed slot and rejects faulty responses or an unavailable verifier. Literal code detection covers standalone contiguous digits. Reworded codes, indirect giveaways and combinations of otherwise supported lines still need semantic and human review.

The runtime generator calls the writer and verifier with separate model settings. The canonical case remains available when a rewrite fails. Use a fresh isolated case review for accepted candidates, then cold-play the final presentation to check that the reviewed copy appears at the correct gates. [Generation pipeline and settings](v2_generation_notes.md)

## Controlled comparison after owner approval

1. Freeze the canonical *The Queen’s Fare* case as one private artifact and record its revision and hash. Pick the same fixed slots for each writer, starting with the briefing, an early observation, a historical document and a gated statement. Use the same slot-specific sources, prompt, output schema, generation settings supported by both models, and initial requests. Use the rest of the case's canonical copy in both playable versions. Compare a lightweight and higher-capability writer under distinct model IDs. Keep the fidelity verifier and independent critic model fixed across arms.
2. Predeclare one writer and one factual-verifier request per arm and up to seven detective requests per admitted candidate. Use explicit elapsed-time, request and token limits with provider retries disabled. Record unreported usage and retain its reservation. [Comparison runbook and current caps](v2_generation_notes.md)
3. Store per arm the model IDs, fixture hash, output validity, factual and logical outcomes plus any separate advisory review, per-axis proof accuracy against private truth, timeouts and fallback reason, stage and total monotonic latency, and actual reported request/input/output counts. Report counts and denominators for rejected, unavailable and approved attempts. Use the provider's dated prices for the actual model and billing tier. Multiply billable input and output counts by their respective per-token rates and record cache or thinking charges as applicable, with unknown usage clearly identified. Mask arm identity during human review. Keep raw narratives and detailed findings in restricted review artifacts.
4. Give each playable variant a neutral label. Assign each cold player to one arm and balance assignments where possible. Because the solution is shared, a second playthrough cannot measure first-play deduction. Separate editors can compare randomized excerpts side by side without model labels and record which wording better preserves meaning and invites investigation. Discuss individual outcomes and disagreements. Repeat or expand only after reviewing the pilot. The optional [generation and critic benchmark](v2_generation_notes.md) measures the template-selection pipeline separately and uses its own approved budget.

## Spoiler-free cold playtest card

Give the player only the normal game entry point. Keep the walkthrough and this review's private examples out of the session. Ask these questions without coaching, recording the evidence/statement title and elapsed time where practical.

| When | Ask or observe |
|---|---|
| After the briefing | What happened? What has made you want to investigate? Who or what matters to you so far? |
| After a discovery | What did you learn, in your own words? What do you want to check next? |
| Before and after a major interview or discovery | What explanations still fit? Did anything change your mind? What made the difference? |
| When the player pauses or rereads | What are you trying to understand? Were you weighing evidence or trying to decode the wording? Record frustration and any hints needed. |
| At resolution | Which discoveries felt satisfying? Did the outcome follow from what you found? Would you want to play another case? Record finish time or where play stopped. |

Record build and variant, prior exposure, completion, hints, time, actual observations and the player's words. Start with the integrated flagship and only move on to other templates if time permits. Release requires human sign-off after an uncoached playtest. Check that the opening gives a real reason to continue, key clues are explainable in the player's own words, competing theories survive until corroboration, at least two discoveries can change a theory, and the resolution feels earned. Fix blockers and replay with fresh readers. Time is diagnostic, with the intended normal playthrough around 15–25 minutes. The automated results cannot stand in for enjoyment.

## Offline verification

```sh
uv run pytest -q
uv run python -m evaluation.v2_generation_eval
```

The narrative examples are independent of the production mysteries. Tests script the critic and verifier, exercise the real SDK critic flow through fake responses, and verify runtime rejection, revision, redaction, fidelity payload scope and fail-closed behavior. These tests establish enforcement and plumbing. Semantic accuracy, provider latency, relative writing quality, and cold-player experience require separate measurements. No paid comparison or cold playtest was performed for this change.
