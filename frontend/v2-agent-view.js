import {node} from "./v2-dom.js";

const entries = {
  suspect: ["Character agent", "Compose a suspect reply"],
  wording_verifier: ["Wording verifier", "Review the wording against allowed facts"],
  director: ["NPC director", "Choose an eligible guest reaction"],
  architect: ["Mystery architect", "Draft the mystery structure"],
  writer: ["Narrative writer", "Write the case presentation"],
  factual_verifier: ["Factual verifier", "Check the presentation against case facts"],
  critic: ["Independent critic", "Try to solve the mystery"],
  critic_survey: ["Game state", "Prepare the detective’s player-equivalent survey"],
  critic_tool: ["Critic tool", "Run an investigation batch"],
  critic_validation: ["Game state", "Check the critic’s answer · advisory"],
  overlay_validation: ["Game state", "Check which presentation edits can be applied"],
  fidelity_validation: ["Game state", "Check the factual review and preserve case rules"],
  generation_attempt: ["Mystery generation", "Start the initial candidate"],
  compile_case: ["Case compiler", "Build and validate the case structure"],
  publish_case: ["Game state", "Validate and open the case"],
  generation_replay: ["Mystery generation", "Recorded generation stage"],
  critic_replay: ["Independent critic", "Recorded critic outcome"],
  generation_check: ["Game state", "Check the mystery generation result"],
  generation_fallback: ["Mystery generation", "Use the authored reference case"],
  check_reply: ["Game state", "Check reply authorization and case revision"],
  prepare_interview: ["Game state", "Prepare the guest’s scoped interview context"],
  verify_wording_result: ["Wording verifier", "Return the wording verdict"],
  record_interview: ["Game state", "Save the interview to the transcript"],
  interview_failure: ["Game state", "Handle the interview failure"],
  check_character_output: ["Game state", "Validate the character result"],
  recover_reply: ["Game state", "Use an authorized recovery reply"],
  apply_director: ["Game state", "Check and apply the guest reaction"],
  move: ["Game state", "Move between rooms"],
  inspect: ["Game state", "Inspect a scene detail"],
  hint: ["Game state", "Look up an available hint"],
  unlock: ["Game state", "Check the lock"],
  respond: ["Game state", "Respond to a challenge"],
  casebook: ["Game state", "Update the casebook"],
  file_case: ["Game state", "Check the accusation"],
};
const statuses = {
  running: "Running", completed: "Completed", rejected: "Rejected", timeout: "Timed out",
  unavailable: "Unavailable", interrupted: "Interrupted", recovered: "Recovered",
  skipped: "Skipped", replay: "Replay",
};
const kinds = {
  live: "Live model", mock: "Offline SDK test", deterministic: "Game rules",
  scripted: "Scripted", recovery: "Deterministic recovery", replay: "Historical",
};
const format = new Intl.NumberFormat();
const has = (labels, key) => Object.hasOwn(labels, key);

const counters = {
  attempt: "Generation attempt", batch: "Investigation batch",
  casebook_evidence: "Evidence discovered by the player", evidence_supplied: "Evidence supplied",
  statements_supplied: "Recorded statements supplied", history_turns: "Previous turns supplied",
  prior_questions: "Previous questions supplied", turn: "Recorded interview turn",
  retractions: "Statements marked superseded", added_evidence: "New evidence recorded",
  added_challenges: "Guest challenges added", locks_requested: "Lock attempts requested",
  interviews_requested: "Witness questions requested", evidence_returned: "New evidence returned to the critic",
  statements_updated: "New or updated statements returned to the critic",
  edits_accepted: "Presentation edits accepted", edits_discarded: "Presentation edits discarded",
};
const checks = {
  prepare_interview: "Validated cited references and applied disclosure gates before preparing this guest’s context.",
  verify_wording_result: "The wording verifier accepted the proposed wording.",
  check_reply: "The game checked authorized disclosures and the current case revision before recording the reply.",
  compile_case: "The deterministic compiler built and validated the case structure.",
  overlay_validation: "The proposed edits passed local checks and are ready for factual review.",
  fidelity_validation: "The candidate passed the factual and structural checks.",
  critic_validation: "The critic correctly identified the culprit, method and motive.",
};
const reasons = {
  timeout: "The operation reached its deadline.",
  unavailable: "The model service or SDK call was unavailable.",
  interrupted: "The request ended before this operation finished.",
  invalid_output: "The result did not match the expected response format.",
  guardrail_rejected: "An output guardrail rejected the result.",
  turn_limit: "The agent reached its turn limit.",
  budget_exhausted: "This case reached its character model budget.",
  provider_rate_limit: "The model provider rate-limited the request.",
  busy: "Another interview was already in progress.",
  stale: "The case changed before the interview could be recorded.",
  selection: "The reply selected material outside its allowed choices.",
  claim_mismatch: "The verified wording did not match the selected testimony.",
  verification_required: "The proposed wording required independent verification.",
  unsupported_assertion: "The verifier found a statement without sufficient support.",
  unauthorized_disclosure: "The verifier rejected material outside the guest’s permitted context.",
  contradiction: "The result conflicted with allowed case facts or testimony.",
  false_admission: "The verifier rejected an unsupported admission.",
  off_topic: "The selected testimony did not answer the question.",
  uncertain: "The verifier could not establish that the wording was safe.",
  canonical_answer: "The game used a case-authorized answer for this question.",
  invalid_case: "The candidate did not pass case structure validation.",
  draft_rejected: "The proposed mystery draft did not pass its checks.",
  presentation_rejected: "The presentation edits did not pass the writer checks.",
  factual_review: "The presentation did not pass factual or structural verification.",
  critic_proof: "The historical critic review found insufficient proof.",
  critic_mismatch: "The critic’s answer did not match the case solution. The verified case remains playable.",
  narrative_quality: "The independent narrative review required changes.",
  batch_limit: "The detective reached the investigation batch limit.",
  no_director_option: "The director returned a decision to skip the guest reaction.",
  director_option_rejected: "The suggested guest reaction was no longer eligible.",
  generation_disabled: "Mystery generation was disabled for this request.",
  generation_fallback: "The generation run ended without a validated candidate.",
};
const deadlines = {
  provider: "Model provider", stage: "Agent stage", route: "Gameplay or generation request",
  sdk_request: "SDK request", model_request: "Model request",
  pipeline_deadline: "Generation pipeline", stage_deadline: "Generation stage",
};

function detailList(event, guest, question, publicView) {
  const data = event.details || {};
  const list = node("dl");
  function add(label, value) {
    list.append(node("dt", label), node("dd", value));
  }
  if (guest) add("Character", guest);
  if (question) add("Player question", question);
  for (const [key, label] of Object.entries(counters)) {
    if (Number.isInteger(data[key])) add(label, format.format(data[key]));
  }
  if (Array.isArray(data.new_testimony)) {
    add("New statements recorded", format.format(data.new_testimony.length));
    for (const position of data.new_testimony) {
      const statement = publicView?.claims[position - 1];
      if (statement && statement.suspect_id === data.character) add("Recorded testimony", statement.text);
    }
  }
  if (has(reasons, data.reason)) add("Outcome", reasons[data.reason]);
  if (has(deadlines, data.timeout_at)) add("Deadline reached", deadlines[data.timeout_at]);
  if (event.status === "completed" && has(checks, event.stage)) add("Check", checks[event.stage]);
  return list;
}

export function mountAgentView(host) {
  const disclosure = node("details");
  disclosure.className = "agent-view";
  const toggle = node("summary", "Agent view");
  const sheet = node("section");
  sheet.className = "agent-sheet";
  const head = node("div");
  head.className = "agent-header";
  const title = node("h2", "Agent activity");
  title.id = "agent-activity-title";
  sheet.setAttribute("aria-labelledby", title.id);
  const close = node("button", "Close");
  close.type = "button";
  function collapse() {
    disclosure.open = false;
    toggle.focus();
  }
  close.onclick = collapse;
  sheet.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      collapse();
    }
  });
  head.append(title, close);
  const note = node("p");
  note.className = "agent-note";
  note.setAttribute("role", "status");
  const list = node("ol");
  list.className = "agent-events";
  list.tabIndex = 0;
  list.setAttribute("aria-label", "Recent activity");
  sheet.append(head, note, list);
  disclosure.append(toggle, sheet);
  host.append(disclosure);

  const rows = new Map();
  const questions = new Map();
  let publicView = null;
  let endpoint = null;
  let scopeHeader;
  let scopeId;
  let modeNote = "";
  let cursor = 0;
  let stream = null;
  let revision = 0;
  let busy = false;
  let timer;
  let inFlight;
  let refresh = false;
  let issue = "";
  let expired = false;
  let activeCount = 0;

  function renderStatus() {
    const info = issue || (activeCount ? `${format.format(activeCount)} running` :
      busy ? "Waiting for activity…" : rows.size ? "" : endpoint ? "Activity will appear as you play." :
        "Start an investigation to see activity.");
    const message = [modeNote, info].filter(Boolean).join(" ");
    if (note.textContent !== message) note.textContent = message;
    note.hidden = !message;
    disclosure.classList.toggle("has-active-call", activeCount > 0);
  }

  function paint(row, event) {
    const [role, action] = entries[event.stage];
    const data = event.details;
    const guest = publicView?.characters.find(person => person.id === data?.character)?.name;
    const question = data?.character && (questions.get(event.request_id) ||
      publicView?.history.find(turn => turn.sequence === data.turn && turn.suspect_id === data.character)?.question);
    row.className = "agent-event";
    row.dataset.status = event.status;
    const header = node("div");
    header.className = "agent-event-heading";
    const historical = has(statuses, event.historical_status) ? ` · ${statuses[event.historical_status]}` : "";
    const state = node("span", statuses[event.status] + historical);
    state.className = "agent-event-status";
    header.append(node("strong", guest && event.stage === "suspect" ? `${role} · ${guest}` : role), state);
    const summary = event.stage === "generation_attempt" && data?.attempt === 2 ? "Start the revision attempt" : action;
    const detail = node("p", summary);
    const chips = [kinds[event.kind]];
    if (event.model) chips.push(event.model);
    if (event.elapsed_ms != null) chips.push(`${format.format(event.elapsed_ms)} ms`);
    if (["live", "mock", "replay"].includes(event.kind) && event.status !== "running") {
      const usage = event.usage;
      if (usage?.input_tokens != null || usage?.output_tokens != null) {
        const number = count => count == null ? "unreported" : format.format(count);
        chips.push(`${number(usage.input_tokens)} in / ${number(usage.output_tokens)} out tokens`);
      } else {
        chips.push("Tokens unreported");
      }
    }
    const content = detailList(event, guest, question, publicView);
    const previous = row.querySelector(".agent-entry-details");
    const restoreFocus = previous?.contains(document.activeElement);
    const fold = previous || node("details");
    if (!previous) {
      fold.className = "agent-entry-details";
      fold.append(node("summary", "Execution details"));
    }
    if (fold.lastElementChild.tagName === "DL") fold.lastElementChild.remove();
    fold.append(content);
    const parts = [header, detail, node("small", chips.join(" · "))];
    if (content.childElementCount) parts.push(fold);
    row.replaceChildren(...parts);
    if (restoreFocus && fold.isConnected) fold.firstElementChild.focus({preventScroll: true});
  }

  function clearRows() {
    list.replaceChildren();
    rows.clear();
    activeCount = 0;
  }

  function read(packet) {
    if (packet.reset || (stream && stream !== packet.stream)) clearRows();
    stream = packet.stream;
    cursor = packet.cursor;
    for (const event of packet.events) {
      if (!has(entries, event.stage) || !has(statuses, event.status) || !has(kinds, event.kind)) continue;
      let item = rows.get(event.id);
      if (!item) {
        item = {row: node("li"), event};
        rows.set(event.id, item);
        list.prepend(item.row);
      }
      item.event = event;
      paint(item.row, event);
    }
    while (rows.size > 200) {
      const [id, {row}] = rows.entries().next().value;
      row.remove();
      rows.delete(id);
    }
    activeCount = [...rows.values()].filter(({event}) => event.status === "running").length;
  }

  function schedule(delay = 0) {
    clearTimeout(timer);
    if (!disclosure.open || !endpoint || expired) return;
    if (inFlight) {
      refresh = true;
      return;
    }
    timer = setTimeout(poll, delay);
  }

  async function poll() {
    if (!disclosure.open || !endpoint || inFlight) return;
    const requestedRevision = revision;
    const controller = new AbortController();
    inFlight = controller;
    const params = new URLSearchParams({after: cursor});
    if (stream) params.set("stream", stream);
    try {
      const response = await fetch(`${endpoint}?${params}`, {
        signal: controller.signal, cache: "no-store", headers: {[scopeHeader]: scopeId},
      });
      if (response.status === 404 && requestedRevision === revision) {
        clearRows();
        issue = "This activity history has expired.";
        expired = true;
        return;
      }
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (requestedRevision === revision) {
        read(data);
        issue = "";
      }
    } catch {
      if (requestedRevision === revision && !controller.signal.aborted) issue = "Activity is unavailable. Reconnecting…";
    } finally {
      inFlight = null;
      renderStatus();
      const delay = refresh || requestedRevision !== revision ? 0 : busy || activeCount ? 650 : 4500;
      refresh = false;
      schedule(delay);
    }
  }

  disclosure.addEventListener("toggle", () => {
    if (disclosure.open) schedule();
    else {
      clearTimeout(timer);
      inFlight?.abort();
    }
  });

  renderStatus();
  return {
    target(path, header, id, mode = "") {
      if (endpoint === path && scopeId === id && modeNote === mode) return;
      revision++;
      inFlight?.abort();
      endpoint = path;
      scopeHeader = header;
      scopeId = id;
      publicView = null;
      questions.clear();
      modeNote = mode;
      cursor = 0;
      stream = null;
      issue = "";
      expired = false;
      clearRows();
      renderStatus();
      schedule();
    },
    setView(view) {
      if (publicView === view) return;
      publicView = view;
      for (const {row, event} of rows.values()) {
        if (event.details?.character) paint(row, event);
      }
    },
    rememberQuestion(id, question) {
      questions.set(id, question);
      if (questions.size > 60) questions.delete(questions.keys().next().value);
    },
    working(value) {
      busy = value;
      renderStatus();
      schedule();
    },
  };
}
