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

The critic returns one grounded note per row. Each has a verbatim excerpt, its public reference and a specific effect on the player. A weakness also needs a concrete revision that preserves facts and gates. Use `strength`, `polish` for a localized issue, or `blocking` for prose that materially undermines comprehension, motivation, deduction, or fairness. The harness requires all six rows for new acceptance and verifies each reference and excerpt against the supplied opening, setting, introduction, discovered evidence or recorded statement. The causality note must cite evidence. See the independent examples in [v2_narrative_fixtures.py](v2_narrative_fixtures.py).

## Three acceptance decisions

- **Logical solvability.** The compiler and engine validate reachability, ambiguity before testimony and unique proof. The detective investigates from a fresh player-scoped session and independently files who, how and why. The harness compares the filing to private truth and checks discovered, admissible proof for each axis. A strong narrative assessment cannot override failed proof or an unresolved logical issue.
- **Factual fidelity.** The compiler produces canonical text. The writer's revised presentation must pass `assess_fidelity` before it becomes a release candidate. The deterministic check compares the structure and runs the case validator. The semantic check compares each changed passage to its authorized source. A missing, uncertain or rejected finding blocks the rewrite. The player-scoped critic sees the candidate through its own investigation and can flag visible inconsistencies.
- **Narrative quality.** An invalid anchor, missing review or grounded `blocking` note rejects the generation attempt, even with a valid filing. `polish` notes remain available for private evaluation. Generation allows one revision, uses allowlisted feedback, and returns the labeled reference fallback if no candidate passes. Keep detailed findings outside public views, traces and ordinary logs.

## Writer integration

Use the frozen, validated case as the authority. Resolve a writer's typed text edits by stable slot on the server. Reject unknown or duplicated slots before creating a separate candidate. The current fidelity allowlist permits changes to title, briefing, personal alibi, room descriptions, introductions and non-puzzle evidence/statement prose. It freezes identity and option labels, object locations, ledger, relationships, motives, provenance, puzzle hints, marks, index and digit-source text, testimony gates and supersession, event disclosures, hypothesis rules, proof and reconstruction. Changes to the allowlist require a deliberate review with the writer owner.

`assess_fidelity(authoritative, candidate, verifier)` rejects structural changes and literal lock codes in new text before the verifier runs. For a changed, structurally valid candidate, the injected verifier receives only changed `{key, source, candidate}` pairs. Supply `FIDELITY_INSTRUCTIONS` and `FidelityVerdict` to the verifier adapter. The source for each row is the canonical text authorized for that slot. Keep other evidence, private profiles, ledger, proof and solution outside this payload. The verifier checks every assertion, material omission and stronger implication, including changed times, uncertainty or attribution, invented physical details, early disclosures and conclusions that remove the player's ability to reason. The harness requires exactly one valid finding per changed slot and rejects faulty responses or an unavailable verifier. Literal code detection covers standalone contiguous digits. Reworded codes, indirect giveaways and combinations of otherwise supported lines still need semantic and human review.

The runtime generator calls the writer and verifier with separate model settings. The canonical case remains available when a rewrite fails. Use a fresh isolated case review for accepted candidates, then cold-play the final presentation to check that the reviewed copy appears at the correct gates. [Generation pipeline and settings](v2_generation_notes.md)

## Controlled comparison after owner approval

1. Freeze the canonical *The Queen’s Fare* case as one private artifact and record its revision and hash. Pick the same fixed slots for each writer, starting with the briefing, an early observation, a historical document and a gated statement. Use the same slot-specific sources, prompt, output schema, generation settings supported by both models, and initial requests. Use the rest of the case's canonical copy in both playable versions. Compare a lightweight and higher-capability writer under distinct model IDs. Keep the fidelity verifier and independent critic model fixed across arms.
2. Predeclare one attempt per writer, one fidelity request per structurally valid candidate, and up to five detective requests per admitted candidate. Skip remaining stages on rejection, budget denial, or provider failure. The pilot ceiling is **14 provider requests, 3 minutes total**, including up to 12 seconds per writer run, 15 seconds per verifier run and 22 seconds per critic run. Set zero retries. Cap writer and verifier output at 2,048 tokens each and retain the critic's 2,048-token cap. For the course Vertex models, a conservative shared reservation ceiling using `LiveBudget` is 14 × 1,048,576 input tokens and 28,672 output tokens. Obtain explicit owner-approved call and token limits before the run and enforce any lower agreed limits before transport. Record unreported calls as unknown usage and keep their reservations. A larger run or retries need a separately approved budget.
3. Store per arm the model IDs, fixture hash, output validity, separate fidelity/logic/narrative decisions, per-axis proof accuracy against private truth, timeouts and fallback reason, stage and total monotonic latency, and actual reported request/input/output counts. Report counts and denominators for rejected, unavailable and approved attempts. Use the provider's dated prices for the actual model and billing tier. Multiply billable input and output counts by their respective per-token rates and record cache or thinking charges as applicable, with unknown usage clearly identified. Mask arm identity during human review. Keep raw narratives and detailed findings in restricted review artifacts.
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
