const assets = new URL("./assets/case/", import.meta.url);
const rooms = {
  gallery: "gallery.svg",
  library: "library.svg",
  security: "security.svg",
  study: "study.svg",
};

// The fixed room template pairs each inspectable prop with one public evidence ID.
const props = {
  display_case: ["Display case", "crime_scene"],
  catalog_card: ["Catalog card", "safe_hint"],
  private_letter: ["Private letter", "red_herring"],
  access_register: ["Register", "access_log"],
  safe: ["Safe", "witness_report"],
};

const sources = {
  starter: "Starter case",
  generated: "Generated case",
  fallback: "Starter fallback",
};

const sessions = new WeakMap();

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(label, className, handleClick) {
  const node = element("button", className, label);
  node.type = "button";
  node.addEventListener("click", handleClick);
  return node;
}

function focusTarget(node, key) {
  node.dataset.caseFocus = key;
  return node;
}

function illustration(file, className) {
  const image = element("img", className);
  image.src = new URL(file, assets).href;
  image.alt = "";
  image.width = 960;
  image.height = 480;
  image.draggable = false;
  return image;
}

function roomNav(view, run) {
  const nav = element("nav", "case-rooms");
  nav.setAttribute("aria-label", "Manor rooms");
  for (const room of view.rooms) {
    const key = `room-${room.id}`;
    const control = button(room.name, "case-room", () => {
      if (room.id !== view.current_room) {
        return run("move", {room_id: room.id}, {focus: key});
      }
    });
    if (room.id === view.current_room) control.setAttribute("aria-current", "location");
    if (Object.hasOwn(rooms, room.id)) {
      control.prepend(illustration(rooms[room.id], "case-room-art"));
    }
    nav.append(focusTarget(control, key));
  }
  return nav;
}

function roomScene(room, view, state, run, redraw) {
  const wrapper = element("div", "case-room-scene");
  const heading = element("div", "case-room-heading");
  heading.append(element("h3", "", room.name), element("p", "", room.description));
  const scene = element("div", "case-scene");
  if (Object.hasOwn(rooms, room.id)) {
    scene.append(illustration(rooms[room.id], "case-scene-art"));
  }
  const objects = element("div", "case-objects");
  for (const id of room.objects) {
    const [name, evidenceId] = Object.hasOwn(props, id) ? props[id] : [id.replaceAll("_", " ")];
    const found = view.evidence.some(evidence => evidence.id === evidenceId);
    const lockedSafe = id === "safe" && !view.safe_unlocked;
    const label = id === "safe" ? (lockedSafe ? "Open safe dial" : "Inspect unlocked safe") : `Inspect ${name}`;
    const control = button("", "case-object", () => {
      if (lockedSafe) {
        state.safeOpen = true;
        redraw("safe-digit-0");
        return;
      }
      const previous = state.inspected;
      state.inspected = evidenceId;
      return run("inspect", {object_id: id}, {focus: "inspection", recover: () => {
        state.inspected = previous;
      }});
    });
    control.dataset.object = id;
    control.setAttribute("aria-label", found ? `${label} (collected)` : label);
    if (lockedSafe) control.setAttribute("aria-expanded", String(state.safeOpen));
    if (id === "safe" && !lockedSafe && !found) control.setAttribute("aria-describedby", "case-safe-open");
    control.append(element("span", "case-object-mark", found ? "✓" : ""), element("span", "case-object-name", name));
    if (found) control.classList.add("is-collected");
    objects.append(focusTarget(control, `object-${id}`));
  }
  scene.append(objects);
  wrapper.append(heading, scene);
  return wrapper;
}

function safePanel(state, run, redraw) {
  const form = element("form", "case-safe");
  const top = element("div", "case-safe-heading");
  const close = button("Close dial", "case-text-button", () => {
    state.safeOpen = false;
    redraw("object-safe");
  });
  top.append(element("h4", "", "Safe combination"), close);
  const wheels = element("div", "case-wheels");
  const feedback = element("p", "case-feedback");
  feedback.setAttribute("role", "status");
  const inputs = [];

  function setDigit(index, digit) {
    state.digits[index] = digit;
    inputs[index].value = digit;
    feedback.textContent = "";
    form.classList.remove("has-error");
  }

  for (const [index, digit] of state.digits.entries()) {
    const wheel = element("div", "case-wheel");
    const input = focusTarget(element("input", ""), `safe-digit-${index}`);
    input.type = "text";
    input.inputMode = "numeric";
    input.autocomplete = "off";
    input.maxLength = 1;
    input.pattern = "[0-9]";
    input.required = true;
    input.value = digit;
    input.setAttribute("aria-label", `Safe digit ${index + 1}`);
    inputs.push(input);
    function step(offset) {
      setDigit(index, String((Number(state.digits[index]) + offset + 10) % 10));
    }
    const up = button("⌃", "case-wheel-step", () => step(1));
    up.setAttribute("aria-label", `Increase digit ${index + 1}`);
    const down = button("⌄", "case-wheel-step", () => step(-1));
    down.setAttribute("aria-label", `Decrease digit ${index + 1}`);
    input.addEventListener("focus", () => input.select());
    input.addEventListener("input", () => setDigit(index, input.value.replace(/\D/g, "")));
    input.addEventListener("keydown", event => {
      if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        event.preventDefault();
        step(event.key === "ArrowUp" ? 1 : -1);
        input.select();
      }
    });
    input.addEventListener("paste", event => {
      const code = event.clipboardData.getData("text").trim();
      if (/^[0-9]{3}$/.test(code)) {
        event.preventDefault();
        Array.from(code).forEach((value, position) => setDigit(position, value));
        inputs[2].focus();
      }
    });
    wheel.append(up, input, down);
    wheels.append(wheel);
  }

  const unlock = focusTarget(element("button", "case-primary", "Try combination"), "safe-submit");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const code = state.digits.join("");
    if (!/^[0-9]{3}$/.test(code)) return;
    feedback.textContent = "";
    const result = await run("unlock", {code}, {focus: "object-safe"});
    if (!result) {
      feedback.textContent = "The safe is still locked. Check the combination and try again.";
      form.classList.add("has-error");
    }
  });
  form.append(top, wheels, unlock, feedback);
  return form;
}

function inspectionCard(evidence) {
  const card = focusTarget(element("div", "case-inspection"), "inspection");
  card.tabIndex = -1;
  card.append(
    element("p", "case-kicker", "Filed in evidence board"),
    element("h4", "", evidence.title),
    element("p", "", evidence.text),
  );
  return card;
}

function evidenceBoard(view) {
  const board = element("div", "case-board");
  board.id = "case-evidence";
  board.tabIndex = -1;
  const heading = element("div", "case-board-heading");
  heading.append(
    element("h3", "", "Evidence board"),
    element("span", "case-count", `${view.evidence.length} collected`),
  );
  board.append(heading);
  if (!view.evidence.length) {
    board.append(element("p", "case-empty", "Inspect objects in the manor to collect evidence."));
    return board;
  }

  const papers = element("ul", "case-papers");
  for (const evidence of view.evidence) {
    const paper = element("li", "case-paper");
    const room = view.rooms.find(room => room.id === evidence.room_id);
    paper.append(
      element("p", "case-kicker", room?.name),
      element("h4", "", evidence.title),
      element("p", "", evidence.text),
    );
    papers.append(paper);
  }
  board.append(papers);
  return board;
}

function accusationForm(view, state, run) {
  const panel = element("details", "case-accusation");
  panel.open = state.accusationOpen;
  const summary = focusTarget(element("summary", "", "Make an accusation"), "accusation");
  const form = element("form", "case-accusation-form");
  const label = element("label", "case-suspect-label", "Suspect");
  const select = focusTarget(element("select", ""), "suspect");
  const placeholder = element("option", "", "Choose a suspect");
  placeholder.value = "";
  select.append(placeholder);
  for (const suspect of view.characters) {
    const option = element("option", "", `${suspect.name} · ${suspect.role}`);
    option.value = suspect.id;
    select.append(option);
  }
  select.value = state.suspect;
  label.append(select);

  const evidenceList = element("fieldset", "case-citations");
  evidenceList.append(element("legend", "", "Cite evidence"));
  if (!view.evidence.length) {
    evidenceList.append(element("p", "case-muted", "Collected evidence will appear here."));
  }

  const submit = focusTarget(element("button", "case-primary", "File accusation"), "accusation-submit");
  const feedback = element("p", "case-feedback");
  feedback.setAttribute("role", "status");

  function updateSubmit() {
    submit.disabled = !select.value || !view.evidence.some(evidence => state.citations.has(evidence.id));
    feedback.textContent = "";
  }
  for (const evidence of view.evidence) {
    const citation = element("label", "case-citation");
    const check = focusTarget(element("input", ""), `cite-${evidence.id}`);
    check.type = "checkbox";
    check.checked = state.citations.has(evidence.id);
    check.addEventListener("change", () => {
      if (check.checked) state.citations.add(evidence.id);
      else state.citations.delete(evidence.id);
      updateSubmit();
    });
    citation.append(check, element("span", "", evidence.title));
    evidenceList.append(citation);
  }
  select.addEventListener("change", () => {
    state.suspect = select.value;
    updateSubmit();
  });
  updateSubmit();
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const evidence_ids = view.evidence.filter(evidence => state.citations.has(evidence.id)).map(evidence => evidence.id);
    feedback.textContent = "";
    const result = await run("accuse", {suspect_id: select.value, evidence_ids}, {focus: "result"});
    if (!result) feedback.textContent = "The accusation could not be filed. Check your cited reports and try again.";
  });
  form.append(
    element("p", "case-muted", "Cite the exhibition report, credential register and corridor report."),
    label,
    evidenceList,
    element("p", "case-muted", "Filing your accusation closes the case."),
    submit,
    feedback,
  );
  panel.append(summary, form);
  return panel;
}

function caseResult(view) {
  const {result} = view;
  const culprit = view.characters.find(suspect => suspect.id === result.culprit_id);
  const panel = focusTarget(element("div", "case-result"), "result");
  panel.tabIndex = -1;
  const title = result.correct ? "Case solved" : "Case closed";
  panel.append(
    element("h3", "", title),
    element("p", "case-verdict", result.correct ? "Correct accusation" : "Incorrect accusation"),
  );
  if (culprit) panel.append(element("p", "case-culprit", `Culprit · ${culprit.name}`));
  panel.append(element("h4", "", "Reconstruction"), element("p", "", result.reconstruction));
  return panel;
}

function generationTrace(trace, open) {
  const panel = element("details", "case-trace");
  panel.open = open;
  const list = element("ul", "");
  for (const {role, event, detail} of trace) {
    const item = element("li", "");
    item.append(element("strong", "", `${role} · ${event.replaceAll("_", " ")}`));
    if (detail) item.append(element("p", "", detail));
    list.append(item);
  }
  panel.append(focusTarget(element("summary", "", "Generation trace (redacted)"), "trace"), list);
  return panel;
}

export function renderCase(el, view, action) {
  if (!view) {
    sessions.delete(el);
    const cover = element("div", "case-cover");
    cover.append(
      illustration("manor.svg", "case-scene-art"),
      element("p", "", "Start an investigation to enter Blackwood Manor."),
    );
    el.replaceChildren(cover);
    return;
  }

  let state = sessions.get(el);
  const sameSession = state?.sessionId === view.session_id;
  const active = document.activeElement;
  const priorFocus = sameSession && el.contains(active) ? active.dataset.caseFocus : null;
  const traceOpen = sameSession && el.querySelector(".case-trace")?.open;
  if (!sameSession) {
    state = {sessionId: view.session_id, citations: new Set(), suspect: "", accusationOpen: false};
    sessions.set(el, state);
  } else {
    state.accusationOpen = el.querySelector(".case-accusation")?.open ?? state.accusationOpen;
  }
  if (state.room !== view.current_room) {
    state.room = view.current_room;
    state.inspected = null;
    state.safeOpen = false;
    state.digits = ["0", "0", "0"];
  }

  function moveFocus(key, reveal = false) {
    const target = Array.from(el.querySelectorAll("[data-case-focus]")).find(node => node.dataset.caseFocus === key);
    target?.focus({preventScroll: !reveal});
  }

  async function run(name, body, {focus, recover} = {}) {
    if (state.pending) return;
    state.pending = true;
    state.nextFocus = focus;
    try {
      const updated = await action(name, body);
      if (!updated) recover?.();
      return updated;
    } finally {
      state.pending = false;
      state.nextFocus = null;
    }
  }

  function redraw(focus) {
    state.nextFocus = focus;
    renderCase(el, view, action);
  }

  const masthead = element("div", "case-masthead");
  const toolbar = element("div", "case-toolbar");
  const source = element("p", "case-source", sources[view.source]);
  source.dataset.source = view.source;
  const boardLink = focusTarget(element("a", "", "Evidence board ↓"), "evidence-link");
  boardLink.href = "#case-evidence";
  toolbar.append(source, boardLink);
  masthead.append(toolbar, element("h2", "", view.title), element("p", "case-briefing", view.briefing));
  if (view.source === "fallback") {
    masthead.append(element("p", "case-fallback", "Generation failed. The starter case is open for play."));
  }
  el.replaceChildren(masthead);

  if (view.result) {
    el.append(caseResult(view));
  } else {
    const room = view.rooms.find(room => room.id === view.current_room);
    el.append(roomNav(view, run));
    if (room) el.append(roomScene(room, view, state, run, redraw));
    const inspection = view.evidence.find(evidence => evidence.id === state.inspected);
    if (inspection) el.append(inspectionCard(inspection));
    if (room?.objects.includes("safe")) {
      if (view.safe_unlocked && !view.evidence.some(evidence => evidence.id === props.safe[1])) {
        const status = element("p", "case-safe-open", "Safe unlocked. Inspect it to collect the report.");
        status.id = "case-safe-open";
        el.append(status);
      } else if (!view.safe_unlocked && state.safeOpen) {
        el.append(safePanel(state, run, redraw));
      }
    }
  }

  el.append(evidenceBoard(view));
  if (!view.result) el.append(accusationForm(view, state, run));
  if (view.trace.length && view.source !== "starter") el.append(generationTrace(view.trace, traceOpen));

  const nextFocus = state.nextFocus;
  state.nextFocus = null;
  moveFocus(nextFocus || priorFocus, Boolean(nextFocus));
}
