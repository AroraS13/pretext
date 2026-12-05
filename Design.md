User story: As an enjoyer of strategy/detective type games like Clue, I want a single player dynamic AI agent based murder mystery game, so that I can play this genre of game by myself. 

Traditional single player mystery games have stories that are prewritten, and character interactions that are scripted. A game like this would allow for a fresh and novel experience every time the user plays this game. The LLM interaction will allow our characters to feel like real people, mimicking the gameplay of something like CLUE. 

Design: 

Gameplay: A point and click detective game set in … Manor. There will be four suspects and four rooms with evidence the player must discover, an evidence board. During the game, the player will solve puzzles, explore and then interrogate suspects. They will then confront the characters with evidence and submit an accusation. 

Agent Architecture: 

The Mystery Generator Agent will read our world, character, and puzzle templates. After that it will create a brand new mystery containing the culprit, timeline, motives, evidence, etc. 

The Critic Agent will then attempt to solve the mystery. If it is unable to, it will give that feedback to the generator for fixes. 

Each suspect will be its own agent, with knowledge, objectives, and testimony and conversation history. 

There will be a separate agent for game engine, which will be the ‘game master’

The 5 course concepts we will use are structured output, Run Context / State, Guardrails, Multi agent Generator/Critic Pattern, and an offline evaluation suite. 

Evaluation: We will evaluate the agents based on how well they create a new mystery and evaluate if they are logically solvable, Evaluate suspect behavior, whether suspects maintain a consistent testimony(protecting their private information and their responses to confrontation). We’ll also play the game ourselves to assess whether the game is actually understandable and fun. 

Token Cost: Will calculate after implementation 

Metrics: 
Engagement: Game completion rate, replay rate, and how long they play

Gameplay: Accuracy of accusations, completion of puzzles, and if users abandon halfway through

Agent quality: how well the agents actually perform on their give tasks

Story generation: How often the agents must review and change their story generations

Risks: 

Can the LLMs actually create a good mystery thats logically solvable?

Can the suspects accurately and convincingly lie to the player without making stuff up?

Can we prevent players from extracting information from characters through questionsing? 

Do the interrogations actually feel like a detective game instead of talking to a bunch of chatbots?

Can our agents operate in parallel without a huge cost and a bunch of latency?