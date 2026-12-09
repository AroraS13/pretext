# Pretext

Pretext is an agent-powered detective game set at the Lorn Estate. During a private sale, a ruby necklace is replaced with a glass replica. Explore the estate, collect evidence, and question guests in your own words. In live interviews, suspect agents respond based on what each character knows, remembers, and has been shown. A separate detective agent tests generated mysteries for solvability. Use your casebook to compare accounts and make an accusation that explains who took the necklace, how they did it, and why.

Play Pretext: https://pretext-929339198698.us-central1.run.app/

## Walkthrough 

Start each task from a fresh page.

### 1. Unlock the cabinet recorder

1. Choose **The Queen's Fare · authored investigation** and select **Start investigation**.
2. Select **Lantern cue sheet** and **Examine object**. In **Security Office**, select **Recorder legend** and **Examine object**.
3. Select **Playback compartment**, enter `683`, and select **Try combination**, then **Examine object**.

**Expected result** — **Cabinet recorder strip** appears as collected evidence.

### 2. Resolve an accusation and interview a suspect

1. Start **The Queen's Fare**. Examine **Display cabinet**, **Lantern cue sheet**, **Opening photograph**, and **Jeweller’s invoice slip**.
2. Open **Interview**. On Beatrice Vale’s accusation, select **Defer**, expand **Your personal alibi**, and select **Offer personal alibi**.
3. Select **Edwin Saye** and type “Who had access to the glass copy on this invoice?” Under **Present evidence**, select **Jeweller’s invoice slip**, then choose **Confront with selected references**.

**Expected result** — Beatrice’s accusation moves to **Resolved accusations**, and Saye’s interview record contains his account of ordering the copy.

### 3. Save a casebook note

1. Choose **Offline sample · The Wren Clock** and select **Start investigation**.
2. Select **Clock dais** and **Examine object**.
3. Open **Casebook**, select **Clock dais**, and choose **Pin to your timeline**. Enter “Check how this record fits the opening” and select **Save note**.
4. Switch to **Explore**, then return to **Casebook**.

**Expected result** — The case is titled **The Wren Clock’s Last Strike**. The **Clock dais** pin and note are still saved.


Notes: There are still some infrequent known bugs in generation and character communication. If the call fails, please retry up to twice, it should work. 


## Course concepts

| Concept | Implementation |
| --- | --- |
| Structured output | [Mystery draft](pretext_agents/v2_generation_draft.py), [agent schemas](pretext/v2/contracts.py) |
| Run context and state | [Suspect context](pretext_agents/v2_suspect.py), [game state](pretext/v2/engine.py) |
| Guardrails | [Suspect output guardrail](pretext_agents/v2_suspect.py), [wording verifier](pretext_agents/v2_suspect_verifier.py) |
| Generator and independent critic | [Generation pipeline](pretext_agents/v2_generation.py), [critic review](pretext_agents/v2_critic_review.py) |
| Offline evaluation | [Generation evaluation](evaluation/v2_generation_eval.py), [suspect evaluation](evaluation/v2_suspect_offline.py) |


