// Shared V2 shell. Child renderers receive only GameView and the serialized action adapter.
import {button, node} from "./v2-dom.js";
import {renderCaseView} from "./v2-case.js";
import {renderInterviewView} from "./v2-interview.js";

const notice = document.querySelector("#notice");
const panel = document.querySelector("#panel");
const heading = document.querySelector("#investigation");
const nav = document.querySelector("#views");
const views = new Map([
  ["explore", "Explore"], ["interview", "Interview"],
  ["casebook", "Casebook"], ["accusation", "Accusation"],
]);
let view = null;
let tab = "explore";
let busy = false;

async function request(path, body = {}) {
  if (busy) return null;
  const focusId = document.activeElement?.id;
  busy = true;
  panel.inert = true;
  nav.inert = true;
  document.querySelector("#start").disabled = true;
  notice.textContent = "Working…";
  try {
    const response = await fetch(path, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Request failed. Please try again.");
    if (!view || (data.view || data).session_id !== view.session_id) tab = "explore";
    const previousEvents = new Set(view?.events.map(event => event.id) || []);
    view = data.view || data;
    const newEvent = view.events.some(event => !previousEvents.has(event.id));
    notice.textContent = data.hint || (newEvent ? "A guest has raised a challenge. Open Interviews to respond." :
      data.turn ? "Interview recorded." : "");
    render();
    return data;
  } catch (error) {
    notice.textContent = error.message;
    return null;
  } finally {
    busy = false;
    panel.inert = false;
    nav.inert = false;
    document.querySelector("#start").disabled = false;
    if (focusId) document.getElementById(focusId)?.focus();
  }
}

function action(name, body) {
  return request(`/api/v2/sessions/${encodeURIComponent(view.session_id)}/${name}`, body);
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
  const source = {handcrafted: "Reference case", generated: "Generated case", fallback: "Handcrafted fallback"};
  heading.replaceChildren(node("small", source[view.source]), node("h2", view.title), node("p", view.briefing));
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

document.querySelector("#start").onclick = () => request("/api/v2/sessions");
render();
