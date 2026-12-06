import {button, field, node} from "./v2-dom.js";

const sessions = new WeakMap();
const limit = 8;
const portraits = new Set(["curator", "collector", "butler", "investor"]);
const attitudes = {
  neutral: "Even",
  guarded: "Guarded",
  defensive: "Defensive",
  cooperative: "Cooperative",
};
const eventStatuses = {
  pending: "Awaiting response",
  deferred: "Set aside",
  answered: "Answered",
  dismissed: "Dismissed",
};

function styled(tag, className, text) {
  const el = node(tag, text);
  el.className = className;
  return el;
}

function loadStyles() {
  if (document.querySelector("#v2-interview-style")) return;
  const stylesheet = node("link");
  stylesheet.id = "v2-interview-style";
  stylesheet.rel = "stylesheet";
  stylesheet.href = new URL("./v2-interview.css", import.meta.url).href;
  document.head.append(stylesheet);
}

function portrait(person, large = false) {
  const image = styled("img", large ? "vi-portrait" : "vi-thumbnail");
  if (portraits.has(person.id)) {
    image.src = new URL(`./assets/suspects/v2-${person.id}.svg`, import.meta.url).href;
  }
  image.alt = "";
  image.width = 360;
  image.height = 400;
  return image;
}

function picker(items, caption, selected, refresh) {
  const details = styled("details", "vi-references");
  const summary = node("summary");
  const group = node("div");
  details.append(summary, group);
  if (!items.length) group.append(styled("p", "vi-muted", "No references recorded yet."));
  const available = new Set(items.map(item => item.id));
  for (const id of selected) {
    if (!available.has(id)) selected.delete(id);
  }
  const checkboxes = items.map(item => {
    const input = node("input");
    input.type = "checkbox";
    input.checked = selected.has(item.id);
    input.onchange = () => {
      if (input.checked && selected.size < limit) selected.add(item.id);
      else selected.delete(item.id);
      refresh();
    };
    const label = field("", input);
    label.className = "vi-reference";
    label.append(node("span", item.label));
    group.append(label);
    return {input, id: item.id};
  });
  details.open = selected.size > 0;
  return {
    details,
    update(blocked) {
      summary.textContent = selected.size ? `${caption} (${selected.size}/${limit})` : caption;
      for (const {input, id} of checkboxes) {
        input.checked = selected.has(id);
        input.disabled = blocked || (!input.checked && selected.size === limit);
      }
    },
  };
}

function activeEvent(event) {
  return event.status === "pending" || event.status === "deferred";
}

function renderEvents(view, state, name, items, run, updates) {
  const inbox = styled("section", "vi-events");
  const open = view.events.filter(activeEvent);
  const archived = view.events.filter(event => !activeEvent(event));
  if (!view.events.length) return inbox;
  inbox.setAttribute("aria-label", "Guest accusations");
  inbox.append(styled("h3", "vi-inbox-title", "Guest accusations"));

  function card(event) {
    const againstPlayer = event.target_id === "player";
    const box = styled("article", "vi-event");
    if (againstPlayer && activeEvent(event)) box.classList.add("vi-event-player");
    const heading = styled("div", "vi-event-title");
    heading.append(node("h4", `${name(event.actor_id)} accuses ${name(event.target_id)}`),
      styled("span", "vi-event-status", eventStatuses[event.status]));
    box.append(heading, styled("p", "vi-label", "Guest claim · unverified"), node("blockquote", event.claim));
    if (event.response) box.append(styled("p", "vi-label", "Response on record"), node("p", event.response));
    if (!activeEvent(event) || view.result) return box;

    if (!state.eventReferences.has(event.id)) state.eventReferences.set(event.id, new Set());
    const selected = state.eventReferences.get(event.id);
    const refs = picker(items, "Cite recorded references", selected, () => state.update());
    const actions = styled("div", "vi-actions");
    const send = (response, useAlibi = false) => {
      const trigger = box.contains(document.activeElement) ? document.activeElement : null;
      const cited = response === "challenge" || (response === "defend" && !useAlibi);
      const payload = {
        event_id: event.id, action: response, use_personal_alibi: useAlibi,
        cited_ids: cited ? [...selected] : [],
      };
      void run("events/respond", payload, "Recording your response…", () => {
        if (response !== "defer") state.eventReferences.delete(event.id);
      }, () => trigger);
    };
    const challenge = button("Challenge with references", () => send("challenge"));
    actions.append(challenge);
    let defend;
    let offer;
    if (againstPlayer) {
      defend = button("Defend with references", () => send("defend"));
      actions.prepend(defend);
      if (view.player_alibi) {
        const alibi = styled("details", "vi-alibi");
        offer = button("Offer personal alibi", () => send("defend", true));
        alibi.append(node("summary", "Your personal alibi"), node("blockquote", view.player_alibi), offer);
        box.append(alibi);
      }
    }
    const dismiss = button("Dismiss", () => send("dismiss"));
    const defer = event.status === "pending" ? button("Defer", () => send("defer")) : null;
    if (defer) actions.append(defer);
    actions.append(dismiss);
    box.append(refs.details, actions);
    updates.push(() => {
      const busy = Boolean(state.pending);
      const unavailable = busy || !selected.size;
      refs.update(busy);
      challenge.disabled = unavailable;
      if (defend) defend.disabled = unavailable;
      if (offer) offer.disabled = busy;
      if (defer) defer.disabled = busy;
      dismiss.disabled = busy;
    });
    return box;
  }

  // Give player-directed claims precedence without hiding challenges to other guests.
  open.sort((a, b) => Number(b.target_id === "player") - Number(a.target_id === "player"));
  inbox.append(...open.map(card));
  if (archived.length) {
    const archive = styled("details", "vi-event-archive");
    archive.append(node("summary", `Resolved accusations (${archived.length})`), ...archived.map(card));
    inbox.append(archive);
  }
  return inbox;
}

function renderTurn(turn, marks) {
  const row = styled("li", "vi-turn");
  row.append(styled("p", "vi-label", "You"), styled("p", "vi-questioned", turn.question),
    styled("p", "vi-label", attitudes[turn.attitude] ?? attitudes.neutral), styled("p", "vi-spoken", turn.reply));
  if (turn.claim_ids.length) {
    const claims = styled("ul", "vi-claims");
    for (const id of turn.claim_ids) {
      const claim = marks.get(id);
      if (claim) {
        claims.append(node("li", `${claim.superseded ? "Retracted statement" : "Recorded statement"} · ${claim.text}`));
      }
    }
    if (claims.children.length) row.append(claims);
  }
  return row;
}

function renderEncounter(person, history, claims, mode) {
  const encounter = styled("div", "vi-encounter");
  const latest = history.at(-1);
  const mood = latest && Object.hasOwn(attitudes, latest.attitude) ? latest.attitude : "neutral";
  encounter.dataset.attitude = mood;
  const scene = styled("figure", "vi-scene");
  scene.append(portrait(person, true));
  const dialogue = styled("div", "vi-dialogue");
  dialogue.append(styled("p", "vi-label", person.role), styled("h3", "vi-name", person.name));
  if (latest) {
    dialogue.append(styled("span", "vi-attitude", attitudes[mood]), styled("p", "vi-questioned", latest.question),
      styled("blockquote", "vi-reply", latest.reply));
    if (latest.claim_ids.some(id => claims.get(id)?.superseded)) {
      dialogue.append(styled("p", "vi-muted", "This exchange includes a statement later retracted."));
    }
  } else {
    dialogue.append(styled("p", "vi-introduction", person.introduction));
  }
  if (mode === "scripted") dialogue.append(styled("small", "vi-mode", "Scripted offline interview"));
  encounter.append(scene, dialogue);
  return encounter;
}

export function renderInterviewView(el, view, action) {
  loadStyles();
  let state = sessions.get(el);
  if (state?.sessionId !== view.session_id) {
    state = {sessionId: view.session_id, personId: view.characters[0].id, drafts: new Map(),
      eventReferences: new Map(), pending: "", message: "", failed: false};
    sessions.set(el, state);
  }
  const person = view.characters.find(character => character.id === state.personId) ?? view.characters[0];
  const history = view.history.filter(turn => turn.suspect_id === person.id)
    .sort((first, second) => first.sequence - second.sequence);
  const claims = new Map(view.claims.map(claim => [claim.id, claim]));
  const name = id => id === "player" ? "you" : view.characters.find(character => character.id === id)?.name ?? id;
  const evidence = view.evidence.map(item => ({id: item.id, label: `Evidence · ${item.title}`}));
  const statements = view.claims.map(item => ({
    id: item.id,
    label: `${item.superseded ? "Retracted statement" : "Statement"} · ${name(item.suspect_id)} · ${item.text}`,
  }));
  const updates = [];
  const root = styled("div", "vi-room");
  const status = styled("p", "vi-status");
  status.setAttribute("role", "status");

  async function run(endpoint, payload, progress, success, retryControl) {
    if (state.pending || view.result) return;
    const startedInside = root.contains(document.activeElement);
    state.pending = progress;
    state.message = "";
    state.failed = false;
    state.update();
    try {
      if (await action(endpoint, payload)) {
        success();
        state.message = endpoint === "interrogate" ? "Reply recorded." : "Response recorded.";
      } else {
        state.failed = true;
      }
    } catch {
      state.failed = true;
    } finally {
      if (state.failed) state.message = "That action did not complete. You can try again.";
      state.pending = "";
      if (sessions.get(el) === state) {
        state.update();
        if (startedInside && document.activeElement === document.body) {
          const focus = state.failed ? retryControl() : el.querySelector("#vi-question");
          focus?.focus({preventScroll: true});
        }
      }
    }
  }

  root.append(renderEvents(view, state, name, [...evidence, ...statements], run, updates));
  const title = styled("h2", "vi-title", "Interviews");
  const cast = styled("div", "vi-cast");
  cast.setAttribute("role", "group");
  cast.setAttribute("aria-label", "Choose a suspect");
  for (const character of view.characters) {
    const select = button("", () => {
      if (state.personId === character.id) return;
      state.personId = character.id;
      state.message = "";
      state.failed = false;
      renderInterviewView(el, view, action);
      document.getElementById(select.id)?.focus();
    });
    select.className = "vi-character";
    select.id = `vi-pick-${character.id}`;
    select.setAttribute("aria-pressed", String(person.id === character.id));
    const identity = node("span");
    identity.append(node("strong", character.name), node("small", character.role));
    select.append(portrait(character), identity);
    cast.append(select);
    updates.push(() => { select.disabled = Boolean(state.pending); });
  }
  root.append(title, cast, renderEncounter(person, history, claims, view.interview_mode), status);

  if (!state.drafts.has(person.id)) {
    state.drafts.set(person.id, {question: "", evidence: new Set(), claims: new Set()});
  }
  const draft = state.drafts.get(person.id);
  if (!view.result) {
    const form = styled("form", "vi-interview-form");
    const question = node("textarea");
    question.id = "vi-question";
    question.maxLength = 500;
    question.rows = 2;
    question.oninput = () => {
      draft.question = question.value;
      state.update();
    };
    const showEvidence = picker(evidence, "Present evidence", draft.evidence, () => state.update());
    const showClaims = picker(statements, "Present a recorded statement", draft.claims, () => state.update());
    const ask = styled("button", "vi-primary", "Ask question");
    ask.type = "submit";
    const confront = button("Confront with selected references", () => submit(true));
    const actions = styled("div", "vi-actions");
    actions.append(ask, confront);
    form.append(field("Your question", question), showEvidence.details, showClaims.details, actions);
    form.onsubmit = event => {
      event.preventDefault();
      submit(false);
    };
    root.append(form);

    function submit(withReferences) {
      const selected = draft.evidence.size || draft.claims.size;
      if (withReferences && !selected) return;
      const prompt = draft.question.trim() || (withReferences ? "What do you make of these references?" : "");
      if (!prompt) return;
      void run("interrogate", {
        suspect_id: person.id, question: prompt,
        presented_evidence_ids: withReferences ? [...draft.evidence] : [],
        presented_claim_ids: withReferences ? [...draft.claims] : [],
      }, `Waiting for ${person.name}…`, () => {
        draft.question = "";
        if (withReferences) {
          draft.evidence.clear();
          draft.claims.clear();
        }
      }, () => question);
    }

    updates.push(() => {
      const blocked = Boolean(state.pending);
      question.disabled = blocked;
      if (question.value !== draft.question) question.value = draft.question;
      showEvidence.update(blocked);
      showClaims.update(blocked);
      ask.disabled = blocked || !draft.question.trim();
      confront.disabled = blocked || !(draft.claims.size || draft.evidence.size);
    });
  }

  const transcript = styled("details", "vi-transcript");
  transcript.append(node("summary", `Interview record (${history.length})`));
  if (history.length) {
    const turns = styled("ol", "vi-history");
    turns.append(...history.map(turn => renderTurn(turn, claims)));
    transcript.append(turns);
  } else {
    transcript.append(styled("p", "vi-muted", "No questions asked yet."));
  }
  root.append(transcript);
  el.replaceChildren(root);

  state.update = () => {
    const message = view.result ? "Case closed. The interview record is available to review." :
      state.pending || state.message;
    if (status.textContent !== message) status.textContent = message;
    status.classList.toggle("vi-failure", state.failed);
    for (const update of updates) update();
  };
  state.update();
}
