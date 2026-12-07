import {node} from "./v2-dom.js";

const entries = {
  suspect: ["Character agent", "Compose a suspect reply"],
  wording_verifier: ["Wording verifier", "Review the wording against allowed facts"],
  director: ["NPC director", "Choose an eligible guest reaction"],
  architect: ["Mystery architect", "Draft the mystery structure"],
  writer: ["Narrative writer", "Write the case presentation"],
  factual_verifier: ["Factual verifier", "Check the presentation against case facts"],
  critic: ["Independent critic", "Investigate or review the candidate mystery"],
  compile_case: ["Case compiler", "Build and validate the case structure"],
  publish_case: ["Game state", "Validate and open the case"],
  generation_replay: ["Mystery generation", "Recorded generation stage"],
  critic_replay: ["Independent critic", "Recorded acceptance review"],
  generation_check: ["Game state", "Check the mystery generation result"],
  generation_fallback: ["Mystery generation", "Use the authored reference case"],
  check_reply: ["Game state", "Check and record the reply"],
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
    row.className = "agent-event";
    row.dataset.status = event.status;
    const header = node("div");
    header.className = "agent-event-heading";
    const historical = has(statuses, event.historical_status) ? ` · ${statuses[event.historical_status]}` : "";
    const state = node("span", statuses[event.status] + historical);
    state.className = "agent-event-status";
    header.append(node("strong", role), state);
    const detail = node("p", action);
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
    row.replaceChildren(header, detail, node("small", chips.join(" · ")));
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
      let row = rows.get(event.id);
      if (!row) {
        row = node("li");
        rows.set(event.id, row);
        list.prepend(row);
      }
      paint(row, event);
    }
    while (rows.size > 200) {
      const [id, row] = rows.entries().next().value;
      row.remove();
      rows.delete(id);
    }
    activeCount = [...rows.values()].filter(row => row.dataset.status === "running").length;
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
      modeNote = mode;
      cursor = 0;
      stream = null;
      issue = "";
      expired = false;
      clearRows();
      renderStatus();
      schedule();
    },
    working(value) {
      busy = value;
      renderStatus();
      schedule();
    },
  };
}
