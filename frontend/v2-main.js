// Shared V2 shell. Child renderers receive only GameView and the serialized action adapter.
import {button, node} from "./v2-dom.js";
import {renderCaseView} from "./v2-case.js";
import {renderInterviewView} from "./v2-interview.js";
import {mountAgentView} from "./v2-agent-view.js";

const notice = document.querySelector("#notice");
const panel = document.querySelector("#panel");
const heading = document.querySelector("#investigation");
const nav = document.querySelector("#views");
const launcher = document.querySelector("#case-launcher");
const choice = document.querySelector("#case-choice");
const start = document.querySelector("#start");
const sessions = "/api/v2/sessions";
const activity = mountAgentView(document.querySelector("#agent-view"));
const views = new Map([
  ["explore", "Explore"], ["interview", "Interview"],
  ["casebook", "Casebook"], ["accusation", "Accusation"],
]);
let view = null;
let tab = "explore";
let offlineSample = false;
let generatedReplay = false;
let busy = false;

function showSessionActivity() {
  const mode = view.interview_mode === "scripted" && view.director_mode === "scripted" ?
    "Scripted gameplay. No live model requests during play." : "";
  activity.target(`${sessions}/activity/session`, "X-Alibi-Activity-Session", view.session_id, mode);
  activity.setView(view);
}

async function request(path, body = {}, launch = null, {onError} = {}) {
  if (busy) return null;
  const focusId = document.activeElement?.id;
  const generating = launch === "generated";
  const replaying = launch === "replay";
  const generatedLaunch = generating || replaying;
  busy = true;
  panel.inert = true;
  nav.inert = true;
  start.disabled = choice.disabled = true;
  if (launch) launcher.setAttribute("aria-busy", "true");
  if (generating) start.textContent = "Generating…";
  notice.textContent = generating ? "Generating and checking an experimental mystery…" :
    replaying ? "Loading the factually verified case replay…" : launch ? "Opening the case…" : "Working…";
  activity.working(true);
  try {
    const headers = {"Content-Type": "application/json"};
    if (generatedLaunch) {
      const scope = await fetch(`${sessions}/activity/launches`, {method: "POST"});
      if (!scope.ok) throw new Error("Could not start mystery generation. Please try again.");
      const {launch_id: id} = await scope.json();
      headers["X-Alibi-Activity-Launch"] = id;
      activity.target(`${sessions}/activity/launches`, "X-Alibi-Activity-Launch", id);
    } else if (!launch && view) {
      showSessionActivity();
      if (path.endsWith("/interrogate") && globalThis.crypto?.randomUUID) {
        const correlation = crypto.randomUUID();
        activity.rememberQuestion(correlation, body.question);
        headers["X-Alibi-Activity-Correlation"] = correlation;
      }
    }
    const response = await fetch(path, {
      method: "POST", headers, body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      const detail = typeof data.detail === "string" ? data.detail : "Request failed. Please try again.";
      notice.textContent = detail;
      onError?.({status: response.status, detail});
      return null;
    }
    const next = data.view || data;
    const newSession = view?.session_id !== next.session_id;
    const previousEvents = new Set(newSession ? [] : view.events.map(event => event.id));
    if (newSession) {
      tab = "explore";
      offlineSample = launch?.startsWith("offline/") ?? false;
      generatedReplay = launch === "replay" && next.source === "generated";
    }
    view = next;
    showSessionActivity();
    const newEvent = view.events.some(event => !previousEvents.has(event.id));
    const critic = view.trace?.at(-1);
    if (newSession && view.source === "fallback") {
      notice.textContent = "No validated generated case was available. The Queen's Fare is ready to play.";
    } else if (newSession && view.source === "generated" && critic?.role === "critic" && critic.event !== "review_passed") {
      const status = critic.event === "timeout" ? "timed out" : critic.event === "unavailable" ? "was unavailable" : "did not pass";
      notice.textContent = `The advisory critic check ${status}. The factually verified case is ready to play.`;
    } else {
      notice.textContent = data.hint || (newEvent ? "A guest has raised a challenge. Open Interview to respond." :
        data.turn?.provenance === "deterministic_recovery" ? "Canonical response recorded." :
        data.turn ? "Interview recorded." : "");
    }
    render();
    return data;
  } catch {
    const detail = "Request failed. Please try again.";
    notice.textContent = detail;
    onError?.({detail});
    return null;
  } finally {
    busy = false;
    activity.working(false);
    panel.inert = false;
    nav.inert = false;
    start.disabled = choice.disabled = false;
    launcher.removeAttribute("aria-busy");
    start.textContent = view?.result ? "Start another investigation" : "Start investigation";
    if (focusId && !document.querySelector("#agent-view").contains(document.activeElement)) {
      document.getElementById(focusId)?.focus();
    }
  }
}

function action(name, body, options) {
  return request(`${sessions}/${encodeURIComponent(view.session_id)}/${name}`, body, null, options);
}

function render() {
  nav.hidden = !view;
  nav.replaceChildren();
  panel.replaceChildren();
  if (!view) {
    const image = node("img");
    image.src = "/static/assets/case/manor.svg";
    image.className = "room-art";
    image.alt = "";
    panel.append(image);
    return;
  }
  const source = {
    handcrafted: offlineSample ? "Offline sample" : "The Queen's Fare · authored investigation",
    generated: generatedReplay ? "Factually verified case replay" : "Live generation · experimental",
    fallback: "Authored fallback · The Queen's Fare",
  };
  const mode = view.interview_mode === "agent" ? " · Live characters" : "";
  heading.replaceChildren(node("small", source[view.source] + mode), node("h2", view.title), node("p", view.briefing));
  if (view.result && tab !== "casebook") tab = "accusation";
  for (const [id, label] of views) {
    const control = button(label, () => {
      tab = id;
      render();
      document.getElementById(`tab-${id}`)?.focus();
    });
    control.id = `tab-${id}`;
    if (id === tab) control.setAttribute("aria-current", "page");
    if (view.result && !["casebook", "accusation"].includes(id)) continue;
    nav.append(control);
  }
  if (tab === "interview") renderInterviewView(panel, view, action);
  else renderCaseView(panel, view, action, tab);
}

start.onclick = () => {
  const launch = choice.value;
  const path = launch === "reference" ? sessions :
    launch === "replay" ? `${sessions}/generated` : `${sessions}/${launch}`;
  return request(path, {}, launch);
};
render();
