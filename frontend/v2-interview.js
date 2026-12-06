// Minimal offline reference renderer for interviews and NPC challenges.
import {button, choose, citations, field, node, references} from "./v2-dom.js";

const interviewState = new WeakMap();

function renderEvents(el, view, action) {
  const name = id => id === "player" ? "you" : view.characters.find(person => person.id === id).name;
  for (const event of view.events) {
    const box = node("article");
    box.className = "event";
    box.append(node("h4", `${name(event.actor_id)} challenges ${name(event.target_id)}`), node("p", event.claim));
    if (event.response) box.append(node("p", event.response));
    if (event.status === "pending" || event.status === "deferred") {
      const cited = citations(references(view), "References for your response");
      const send = (response, useAlibi = false) => action("events/respond", {
        event_id: event.id, action: response, use_personal_alibi: useAlibi,
        cited_ids: useAlibi || response === "defer" || response === "dismiss" ? [] : cited.values(),
      });
      box.append(cited.group, button("Challenge with references", () => send("challenge")));
      if (event.target_id === "player") box.append(button("State your alibi", () => send("defend", true)));
      if (event.status === "pending") box.append(button("Defer", () => send("defer")));
      box.append(button("Dismiss", () => send("dismiss")));
    }
    el.append(box);
  }
}

export function renderInterviewView(el, view, action) {
  const state = interviewState.get(el)?.session_id === view.session_id ?
    interviewState.get(el) : {session_id: view.session_id, suspect_id: view.characters[0].id};
  interviewState.set(el, state);
  el.replaceChildren(node("h3", "Interviews"), node("small",
    view.interview_mode === "scripted" ? "Scripted offline interviews" : "Agent interviews"));
  if (view.events.length) {
    el.append(node("p", `Your current suspicion: ${view.suspicion.player} of 5`));
    renderEvents(el, view, action);
  }

  const person = view.characters.find(character => character.id === state.suspect_id);
  const picker = choose(view.characters, "Choose a suspect", person.id);
  picker.id = "interview-picker";
  picker.querySelector('option[value=""]').disabled = true;
  picker.onchange = () => {
    state.suspect_id = picker.value;
    renderInterviewView(el, view, action);
    document.getElementById("interview-picker").focus();
  };
  el.append(field("Speak with", picker), node("p", person.introduction));

  const history = view.history.filter(turn => turn.suspect_id === person.id);
  for (const turn of history) {
    const entry = node("article");
    entry.append(node("h4", "You"), node("p", turn.question), node("h4", person.name), node("p", turn.reply));
    el.append(entry);
  }

  const items = references(view);
  const form = node("form");
  const question = node("textarea");
  question.id = "interview-question";
  question.required = true;
  question.maxLength = 500;
  const evidence = citations(items.filter(item => item.type === "evidence"), "Present evidence");
  const claims = citations(items.filter(item => item.type === "claim"), "Present a recorded statement");
  form.append(field("Your question", question), evidence.group, claims.group, node("button", "Ask"));
  form.onsubmit = async event => {
    event.preventDefault();
    const response = await action("interrogate", {
      suspect_id: person.id, question: question.value, presented_evidence_ids: evidence.values(),
      presented_claim_ids: claims.values(),
    });
    if (response) document.getElementById("interview-question")?.focus();
  };
  el.append(form);
}
