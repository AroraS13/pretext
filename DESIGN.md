User story: 

As an enjoyer of strategy/detective type games like Clue, I want a single player experience with high replay value. I enjoy watching detective movies like Knives Out, and traditional single player detective games contain prewritten stories and character interactions. Although fun, once you play it the first time, you already know all the twists and turns of the storyline. Our AI based detective game will hopefully allow for a fresh and dynamic experience that you can replay over and over.

Design:

Gameplay: 

Pretext is a point and click detective game set in Lorn Manor. There are 5 Rooms with 2-3 clues each, and 5 suspects(including yourself). During the game, the player will explore all rooms, solve puzzles, and interrogate the others to try and piece together the mystery. Finally, with enough information gathered, you can submit an accusation against a character. 

Agent Architecture:

Mystery Generation:

Starts with an Architect Agent, which creates all the mystery aspects of the new story, such as the premise, conflict, motives, and story as a draft. It then hands that to a programmed compiler that converts that into a playable experience to create the clues, puzzles, etc. and checks to make sure the case is logically solvable. 
From here, it’s handed to a Writer Agent, which improves the basic draft into a well written set of descriptions, documents, and potential conversations and then checked by a Verifier Agent that makes sure the Writer didn’t introduce any contradictions or hallucinations. 
Finally, a Critic Agent actually plays through the mystery using the same tools available to the player to ensure the case is solvable and makes sense. 

Character Interaction:

All four characters reuse a shared Suspect Agent. This agent (supported by the deterministic game engine) recieves all the details about a character, such as their current knowledge, story objectives, relationships, and conversation history with the player, and creates the responses to player questions. 
Then, the Interview Verifier Agent checks this response to make sure that its logically sound and does not reveal any information too early. This is then passed back to the game engine which records their testimony. 

NPC Director Agent: 

As the player explores the estate, the game engine will log some of the checkpoints you have hit. At these checkpoints, the director agent will receive certain information such as investigation progress and eligible guest reactions. It can then decide to have a character accuse the player, or a different npc based on the player's current progress, and support from the game engine. 

| Agent | Data read | Data written |
| --- | --- | --- |
| Architect | Mystery templates and rules of the game | Initial mystery draft |
| Writer | Mystery draft and existing story | Improvements to the story and descriptions |
| Factual Verifier | Case facts and rewritten story | Whether the rewritten story is factually consistent |
| Critic | Game state, clues and suspect statements | Investigation actions and final accusation |
| Suspect | Character background, past conversations and presented evidence | Character response and selected testimony |
| Wording Verifier | Suspect response and relevant case facts | Whether the testimony is accurate |
| Director | Collected evidence, recorded statements and suspicion levels | Choice of event or character reaction |

Evaluation: 

Mystery solveability: Once it creates a mystery, we need to ensure that just because its created a logical sounding mystery, its actually solvable. 
We did this by introducing heavy programmatic checks, along with our critic agent, which independently grades the story on playability. One note is that the critic agent was a bit of a bottleneck. We weren't able to achieve fully consistent behavior from this agent so it stayed experimental. 

Character Interaction: Our suspects should behave like real characters, not scripted opponents. Most of the evaluation here was actual manual playtests, to ensure our characters could answer questions, have good conversations, and withhold information until their breakpoint, just like a real person. 

Overall gameplay: 
Some deterministic checks from the gamemaster agent, but lots of manual testing for this aspect as well. 

Token Cost: 
| Metric | Mystery generation (1 mystery) | Character interactions (20 turns) |
| --- | --- | --- |
| Model requests | 7 | 25 |
| Input tokens | 17,204 | 36,281 |
| Output tokens | 4,486 | 1,400 |
| Total tokens | 21,690 | 37,681 |
| Estimated cost | $0.0662 | $0.0144 |

Metrics:

If this were to become a large scale application, we would assess the following metrics: 

Completion Rate: Percent of players playing the game all the way through
Generation Success Rate: Percent of storylines being generated and passing our criteria
Character Latency: How long the AI takes to respond to a user. 
Cost per game

Risks: 

Can the LLMs actually create a good mystery that's logically solvable?

Partially. In the end, although our generation pipeline does work, it’s still unfortunately in an experimental state. The main issue we ran into was that we designed our independent critic agent to overly scrutinize our story. Although this was the right approach, we kept getting failures at this final step.

Can the suspects accurately and convincingly lie to the player without making stuff up?

Mostly. Our characters can deceive the player, but not extremely intelligently. They’ll typically just deflect the question as opposed to outright intelligently deceiving the player. 

Can we prevent players from extracting information from characters through questionsing?

Mostly. We have a series of guardrails in place that stop the character agent from revealing their true actions without proof. There may be ways to get around this though. 

Do the interrogations actually feel like a detective game instead of talking to a bunch of chatbots?

Sometimes. Using Gemini allows our conversations to be immersive, but the immersion can be broken by a couple of bugs we weren't able to fix. Occasionally, the verifier will reject what characters say, which forces the system to output a default response. 

Can our agents operate in parallel without a huge cost and a bunch of latency?

Our overall costs are actually pretty low. Latency was a pretty big factor when making this, so in the end we ended up using small models and more selective verifiers to combat this. 


