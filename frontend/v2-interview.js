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
const replyLabels = {
  deterministic_recovery: "Scripted recovery",
  generated_unverified: "Unverified dialogue",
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

const rejectedReferences = "Those references don’t answer this claim. Try another response or defer.";
const rejectedAlibi = "Your personal alibi does not answer this claim.";

function eventFeedback(response, useAlibi, event, error) {
  if (event?.status === "answered") {
    return {kind: "accepted", text: response === "challenge" ? "Challenge accepted. Your references are in the record." :
      useAlibi ? "Your personal alibi was entered in the record." : "Defense accepted. Your references are in the record."};
  }
  if (event?.status === "deferred") return {kind: "accepted", text: "Set aside. You can return to this accusation."};
  if (event?.status === "dismissed") return {kind: "accepted", text: "Accusation dismissed."};
  if (error === rejectedReferences) {
    return {kind: "insufficient", text: "Insufficient references. The selected records do not establish an answer to this claim. Try a different combination or defer."};
  }
  if (error === rejectedAlibi) return {kind: "insufficient", text: "Your personal alibi doesn’t address this claim. Try citing relevant records or defer."};
  return {kind: "retry", text: "The response could not be recorded. Try again or choose a different response.", response, useAlibi};
}

function renderSidebar(view, state, records) {
  const sidebar = styled("aside", "vi-sidebar");
  sidebar.setAttribute("aria-label", "Interview casebook");
  const notebook = styled("details", "vi-notebook");
  notebook.open = state.notebookOpen ?? !window.matchMedia("(max-width: 54rem)").matches;
  notebook.ontoggle = () => { state.notebookOpen = notebook.open; };
  notebook.append(node("summary", "Casebook at a glance"));

  const {pinned_ids: pinned, notes} = view.casebook;
  const byId = new Map(records.map(record => [record.id, record]));
  const timeline = pinned.map(id => byId.get(id)).filter(Boolean);
  const pinnedIds = new Set(pinned);
  const others = records.filter(record => !pinnedIds.has(record.id));

  function group(title, items, listTag, empty) {
    const section = styled("section", "vi-book-section");
    section.append(node("h3", title));
    if (!items.length) {
      section.append(styled("p", "vi-muted", empty));
      return section;
    }
    const list = node(listTag);
    for (const item of items) {
      const row = node("li");
      const detail = styled("details", "vi-book-record");
      const summary = node("summary");
      summary.append(styled("span", "vi-book-title", item.title), styled("span", "vi-book-snippet", item.text));
      detail.append(summary, styled("p", "vi-book-copy", item.text));
      detail.open = state.notebookRecords.has(item.id);
      detail.ontoggle = () => {
        if (detail.open) state.notebookRecords.add(item.id);
        else state.notebookRecords.delete(item.id);
      };
      row.append(detail);
      if (notes[item.id]) row.append(styled("p", "vi-book-note", `Your note · ${notes[item.id]}`));
      list.append(row);
    }
    section.append(list);
    return section;
  }

  notebook.append(group("Pinned timeline", timeline, "ol", "No records pinned yet."));
  const otherNotes = others.filter(record => notes[record.id]);
  const remaining = others.filter(record => !notes[record.id]);
  if (otherNotes.length) notebook.append(group("Other notes", otherNotes, "ul"));
  if (remaining.length) notebook.append(group("Recorded references", remaining, "ul"));
  sidebar.append(notebook);
  return sidebar;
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
    const feedback = styled("p", "vi-event-feedback");
    feedback.id = `vi-event-feedback-${event.id}`;
    feedback.setAttribute("role", "status");
    feedback.tabIndex = -1;
    function updateFeedback() {
      const report = state.eventFeedback.get(event.id);
      const message = report?.text ?? "";
      if (feedback.textContent !== message) feedback.textContent = message;
      feedback.dataset.kind = report?.kind ?? "";
      return report;
    }
    if (!activeEvent(event) || view.result) {
      box.append(feedback);
      updates.push(updateFeedback);
      return box;
    }

    if (!state.eventReferences.has(event.id)) state.eventReferences.set(event.id, new Set());
    const selected = state.eventReferences.get(event.id);
    const refs = picker(items, "Cite recorded references", selected, () => state.update());
    const actions = styled("div", "vi-actions");
    const send = (response, useAlibi = false) => {
      if (state.pending || view.result) return;
      const cited = response === "challenge" || (response === "defend" && !useAlibi);
      if (cited && !selected.size) return;
      const payload = {
        event_id: event.id, action: response, use_personal_alibi: useAlibi,
        cited_ids: cited ? [...selected] : [],
      };
      state.eventFeedback.set(event.id, {kind: "pending", text: "Submitting your response…"});
      void run("events/respond", payload, "Recording your response…", {
        finish(result, error) {
          const updated = result?.events.find(item => item.id === event.id);
          const report = eventFeedback(response, useAlibi, updated, error);
          state.eventFeedback.set(event.id, report);
          if (updated && !activeEvent(updated)) {
            state.eventReferences.delete(event.id);
            state.archiveOpen = true;
          }
        },
        focus: () => document.getElementById(feedback.id),
      });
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
    const retry = button("Retry response", () => {
      const report = state.eventFeedback.get(event.id);
      if (report?.kind === "retry") send(report.response, report.useAlibi);
    });
    retry.className = "vi-event-retry";
    box.append(refs.details, actions, feedback, retry);
    updates.push(() => {
      const report = updateFeedback();
      const busy = Boolean(state.pending);
      const unavailable = busy || !selected.size;
      refs.update(busy);
      challenge.disabled = unavailable;
      if (defend) defend.disabled = unavailable;
      if (offer) offer.disabled = busy;
      if (defer) defer.disabled = busy;
      dismiss.disabled = busy;
      retry.hidden = report?.kind !== "retry";
      retry.disabled = busy || (!selected.size &&
        (report?.response === "challenge" || (report?.response === "defend" && !report.useAlibi)));
    });
    return box;
  }

  // Give player-directed claims precedence without hiding challenges to other guests.
  open.sort((a, b) => Number(b.target_id === "player") - Number(a.target_id === "player"));
  inbox.append(...open.map(card));
  if (archived.length) {
    const archive = styled("details", "vi-event-archive");
    archive.open = state.archiveOpen;
    archive.ontoggle = () => { state.archiveOpen = archive.open; };
    updates.push(() => {
      if (state.archiveOpen && !archive.open) archive.open = true;
    });
    archive.append(node("summary", `Resolved accusations (${archived.length})`), ...archived.map(card));
    inbox.append(archive);
  }
  return inbox;
}

function renderTurn(turn, marks) {
  const row = styled("li", "vi-turn");
  const label = replyLabels[turn.provenance] ?? attitudes[turn.attitude] ?? attitudes.neutral;
  row.append(styled("p", "vi-label", "You"), styled("p", "vi-questioned", turn.question),
    styled("p", "vi-label", label), styled("p", "vi-spoken", turn.reply));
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
    const label = replyLabels[latest.provenance];
    if (label) {
      dialogue.append(styled("small", "vi-mode", label));
    }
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
      eventReferences: new Map(), eventFeedback: new Map(), notebookRecords: new Set(),
      archiveOpen: false, pending: "", message: "", failed: false};
    sessions.set(el, state);
  }
  const person = view.characters.find(character => character.id === state.personId) ?? view.characters[0];
  const history = view.history.filter(turn => turn.suspect_id === person.id)
    .sort((first, second) => first.sequence - second.sequence);
  const claims = new Map(view.claims.map(claim => [claim.id, claim]));
  const name = id => id === "player" ? "you" : view.characters.find(character => character.id === id)?.name ?? id;
  const evidence = view.evidence.map(item => ({
    id: item.id, label: `Evidence · ${item.title}`, title: `Evidence · ${item.title}`, text: item.text,
  }));
  const statements = view.claims.map(item => {
    const title = `${item.superseded ? "Retracted statement" : "Statement"} · ${name(item.suspect_id)}`;
    return {id: item.id, title, label: `${title} · ${item.text}`, text: item.text};
  });
  const updates = [];
  const root = styled("div", "vi-room");
  const status = styled("p", "vi-status");
  status.setAttribute("role", "status");

  async function run(endpoint, payload, progress, {finish, focus, success}) {
    if (state.pending || view.result) return;
    const startedInside = root.contains(document.activeElement);
    state.pending = progress;
    state.message = "";
    state.failed = false;
    state.update();
    let response;
    let detail;
    const waiting = endpoint === "interrogate" ? setTimeout(() => {
      state.pending = `${progress} Live replies are checked before they are recorded.`;
      state.update();
    }, 4000) : null;
    try {
      response = await action(endpoint, payload, {onError: error => { detail = error.detail; }});
      // The current shell returns null on failure and puts safe detail in its notice.
      if (finish && !response) detail ??= document.getElementById("notice")?.textContent;
    } catch {
      // The shared adapter normally presents its own error and returns null.
    } finally {
      clearTimeout(waiting);
    }
    state.pending = "";
    if (finish) {
      finish(response, detail);
    } else if (response) {
      const recovered = response.turn?.provenance === "deterministic_recovery";
      if (!recovered) success();
      state.message = recovered ?
        "Scripted recovery recorded. Send the question again to retry the live reply." : "Reply recorded.";
    } else {
      state.failed = true;
      state.message = detail || "That action did not complete. You can try again.";
    }
    if (sessions.get(el) === state) {
      state.update();
      if (startedInside && document.activeElement === document.body) focus()?.focus({preventScroll: true});
    }
  }

  const layout = styled("div", "vi-layout");
  const conversation = styled("div", "vi-conversation");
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
  conversation.append(title, cast, renderEncounter(person, history, claims, view.interview_mode), status);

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
    const ask = styled("button", "vi-primary", "Ask without references");
    ask.type = "submit";
    const confront = button("Confront with selected references", () => submit(true));
    const actions = styled("div", "vi-actions");
    actions.append(ask, confront);
    form.append(field("Your question", question), showEvidence.details, showClaims.details, actions);
    form.onsubmit = event => {
      event.preventDefault();
      submit(false);
    };
    conversation.append(form);

    function submit(withReferences) {
      const selected = draft.evidence.size || draft.claims.size;
      if (withReferences && !selected) return;
      const prompt = draft.question.trim() || (withReferences ? "What do you make of these references?" : "");
      if (!prompt) return;
      void run("interrogate", {
        suspect_id: person.id, question: prompt,
        presented_evidence_ids: withReferences ? [...draft.evidence] : [],
        presented_claim_ids: withReferences ? [...draft.claims] : [],
      }, `Waiting for ${person.name}…`, {
        success() {
          draft.question = "";
          if (withReferences) {
            draft.evidence.clear();
            draft.claims.clear();
          }
        },
        focus: () => el.querySelector("#vi-question"),
      });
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
  conversation.append(transcript);
  layout.append(renderSidebar(view, state, [...evidence, ...statements]), conversation);
  root.append(layout);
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
