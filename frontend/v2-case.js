import {button, choose, field, node} from "./v2-dom.js";

const art = "/static/assets/case/v2/";
const caseStates = new WeakMap();
const proofFields = [
  ["suspect_id", "Who", "Choose a suspect", "characters"],
  ["method_id", "How", "Choose a method", "methods"],
  ["motive_id", "Why", "Choose a motive", "motives"],
];
const evidenceFormats = [
  ["photograph", /\b(?:photograph|photo|portrait)\b/i],
  ["clipping", /\b(?:newspaper|clipping)\b/i],
  ["receipt", /\b(?:invoice|receipt)\b/i],
  ["letter", /\b(?:letter|telegram|correspondence)\b/i],
  ["record", /\b(?:catalogue|card|sheet|notice|plan|legend|strip|index|slip|ledger|register|contract)\b/i],
];

// Scenic coordinates are presentation only. A generated case can rename or replace any prop.
const scenery = [
  {name: /gallery/i, art: "gallery", places: [
    [/display|cabinet/i, 51, 56], [/photograph|plate/i, 16, 57],
    [/cue|sheet/i, 76, 52], [/drum|slip/i, 88, 66],
  ]},
  {name: /library/i, art: "library", places: [
    [/invoice/i, 20, 72], [/shipping|insert/i, 40, 65],
    [/inventory|card/i, 59, 70], [/deed|notice/i, 79, 72],
  ]},
  {name: /security|office/i, art: "security", places: [
    [/plan|sightline/i, 18, 31], [/legend|plate/i, 32, 59],
    [/compartment|playback/i, 64, 61],
  ]},
  {name: /study/i, art: "study", places: [
    [/safe.*index|plate/i, 72, 34], [/safe|papers/i, 71, 55],
    [/book|ledger/i, 26, 68],
  ]},
  {name: /music/i, art: "music", places: [
    [/cylinder|recital/i, 58, 54],
  ]},
];
const spareScene = {art: "library", places: scenery[1].places};
const sceneFor = room => scenery.find(scene => scene.name.test(room.name)) || spareScene;
const picture = scene => `${art}${scene.art}.webp`;

function element(tag, className, value) {
  const el = node(tag, value);
  el.className = className;
  return el;
}

function evidenceText(item) {
  // Use the collected title for styling so the wire schema and undiscovered props stay unchanged.
  const format = evidenceFormats.find(([, pattern]) => pattern.test(item.title))?.[0] ?? "observation";
  const copy = element("div", `ac-evidence-copy ac-evidence-copy--${format}`);
  copy.append(...item.text.split("\n\n").map(paragraph => node("p", paragraph)));
  return copy;
}

function label(value) {
  return element("p", "ac-label", value);
}

function primary(value, click) {
  const control = click ? button(value, click) : node("button", value);
  control.className = "ac-primary";
  return control;
}

function status() {
  const message = element("p", "ac-status");
  message.setAttribute("role", "status");
  return message;
}

function heading(text, id) {
  const title = node("h3", text);
  title.id = id;
  title.tabIndex = -1;
  return title;
}

function position(el, [x, y]) {
  el.style.setProperty("--x", `${x}%`);
  el.style.setProperty("--y", `${y}%`);
}

function scenePlacements(scene, props) {
  const assigned = new Map();
  const unused = scene.places.filter(([pattern, x, y]) => {
    const match = props.find(prop => !assigned.has(prop.id) && pattern.test(prop.name));
    if (!match) return true;
    assigned.set(match.id, [x, y]);
    return false;
  });
  for (const prop of props) {
    if (assigned.has(prop.id) || !unused.length) continue;
    const [, x, y] = unused.shift();
    assigned.set(prop.id, [x, y]);
  }
  return assigned;
}

function photo(scene, className) {
  const image = element("img", className);
  image.src = picture(scene);
  image.alt = "";
  return image;
}

function showRoom(root, view, action, state, redraw) {
  const room = view.rooms.find(item => item.id === view.current_room_id);
  const scene = sceneFor(room);
  const props = view.objects.filter(item => item.room_id === room.id);
  const placements = scenePlacements(scene, props);
  const selected = props.find(item => item.id === state.objectId);
  const nav = element("nav", "ac-rooms");
  nav.setAttribute("aria-label", "Manor rooms");
  for (const location of view.rooms) {
    const here = location.id === room.id;
    const control = button("", async () => {
      if (here) return;
      const reply = await action("move", {room_id: location.id});
      if (!reply && control.isConnected) travelStatus.textContent = "You couldn’t enter the room. Try again.";
    });
    control.id = `room-${location.id}`;
    if (here) control.setAttribute("aria-current", "location");
    control.append(photo(sceneFor(location), "ac-room-thumb"), node("span", location.name));
    nav.append(control);
  }
  const travelStatus = status();
  root.append(nav, travelStatus);

  const setSelection = item => {
    state.objectId = item?.id;
    redraw();
    const focus = item ? "ac-inspection-title" : selected?.id;
    document.getElementById(focus)?.focus();
  };

  const layout = element("div", "ac-room-layout");
  const sceneColumn = element("div", "ac-room-column");
  const theatre = element("div", "ac-theatre");
  const title = heading(room.name, "ac-room-title");
  const stage = element("div", "ac-stage");
  stage.setAttribute("role", "group");
  stage.setAttribute("aria-label", `Objects in ${room.name}`);
  stage.append(photo(scene, "ac-scene-image"));

  const floor = element("div", "ac-floor");
  const otherProps = element("div", "ac-other-props");
  for (const item of props) {
    const open = selected?.id === item.id;
    const spot = placements.get(item.id);
    const stateLabel = item.collected ? "recorded" : item.unlocked ? "" : "locked";
    const control = button("", () => setSelection(open ? null : item));
    control.id = item.id;
    control.setAttribute("aria-label", stateLabel ? `${item.name}, ${stateLabel}` : item.name);
    control.setAttribute("aria-expanded", String(open));
    control.setAttribute("aria-controls", "ac-inspection");
    if (spot) {
      control.className = "ac-hotspot";
      if (spot[0] < 22) control.classList.add("ac-hotspot-left");
      if (spot[0] > 82) control.classList.add("ac-hotspot-right");
      position(control, spot);
      const marker = element("span", "ac-marker", item.collected ? "✓" : item.unlocked ? "+" : "◈");
      marker.setAttribute("aria-hidden", "true");
      control.append(marker, element("span", "ac-prop-tag", item.name));
      stage.append(control);
    } else {
      control.textContent = item.name;
      otherProps.append(control);
    }
  }

  theatre.append(stage, floor);
  floor.append(title, node("p", room.description));
  sceneColumn.append(theatre);
  if (otherProps.childElementCount) sceneColumn.append(otherProps);
  const inspection = element("section", "ac-inspection");
  inspection.id = "ac-inspection";
  inspection.setAttribute("aria-labelledby", "ac-inspection-title");
  if (selected) {
    const back = button("Put it down", () => setSelection(null));
    back.className = "ac-text-button";
    const evidence = view.evidence.find(item => item.object_id === selected.id);
    if (evidence || !selected.unlocked) inspection.append(label(evidence ? "Collected evidence" : "Locked compartment"));
    inspection.append(heading(evidence?.title || selected.name, "ac-inspection-title"));
    if (selected.unlocked) {
      const spot = placements.get(selected.id);
      if (spot) {
        const closeup = element("div", "ac-prop-photo");
        closeup.style.backgroundImage = `url("${picture(scene)}")`;
        position(closeup, spot);
        inspection.append(closeup);
      }
      if (evidence) {
        inspection.append(evidenceText(evidence));
      } else {
        const message = status();
        const examine = primary("Examine object", async () => {
          const reply = await action("inspect", {object_id: selected.id});
          if (reply && !inspection.isConnected) document.getElementById("ac-inspection-title")?.focus();
          if (!reply && inspection.isConnected) message.textContent = "You couldn’t examine this object. Try again.";
        });
        examine.id = "ac-examine";
        inspection.append(examine, message);
      }
    } else {
      showLock(inspection, selected, scene, view, action, state, redraw);
    }
    inspection.append(back);
  } else {
    inspection.append(heading("Look closer", "ac-inspection-title"),
      node("p", props.length ? "Select a marked object to examine it." : "There is nothing to examine in this room."));
  }
  layout.append(sceneColumn, inspection);
  root.append(layout);
}

function showLock(el, item, scene, view, action, state, redraw) {
  const id = item.puzzle_id;
  if (!state.locks.has(id)) state.locks.set(id, {digits: ["", "", ""], hint: ""});
  const lock = state.locks.get(id);
  const form = element("form", `ac-lock ac-lock-${scene.art}`);
  const digits = element("fieldset", "ac-wheels");
  digits.append(node("legend", "Set the three wheels"));
  const message = status();

  function setDigit(index, value) {
    lock.digits[index] = value;
    inputs[index].value = value;
  }

  const inputs = lock.digits.map((value, index) => {
    const wheel = element("div", "ac-wheel");
    const input = node("input");
    input.id = `ac-wheel-${index + 1}`;
    input.inputMode = "numeric";
    input.autocomplete = "off";
    input.maxLength = 1;
    input.pattern = "[0-9]";
    input.placeholder = "–";
    input.required = true;
    input.setAttribute("aria-label", `Wheel ${index + 1}`);
    input.value = value;
    input.oninput = () => {
      setDigit(index, input.value.replace(/[^0-9]/g, ""));
      if (input.value) inputs[index + 1]?.focus();
    };
    input.onfocus = () => input.select();
    input.onpaste = event => {
      const pasted = event.clipboardData.getData("text").trim();
      if (!/^[0-9]{3}$/.test(pasted)) return;
      event.preventDefault();
      [...pasted].forEach((digit, position) => setDigit(position, digit));
      inputs[2].focus();
    };
    const step = delta => {
      const current = input.value === "" ? (delta > 0 ? -1 : 0) : Number(input.value);
      setDigit(index, String((current + delta + 10) % 10));
    };
    input.onkeydown = event => {
      if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        event.preventDefault();
        step(event.key === "ArrowUp" ? 1 : -1);
      }
    };
    const turn = (symbol, direction, delta) => {
      const control = button(symbol, () => step(delta));
      control.setAttribute("aria-label", `${direction} wheel ${index + 1}`);
      return control;
    };
    wheel.append(turn("▴", "Advance", 1), input, turn("▾", "Reverse", -1));
    digits.append(wheel);
    return input;
  });

  const hint = button("Ask for a hint", async () => {
    const reply = await action("hint", {puzzle_id: id});
    if (reply?.hint) {
      lock.hint = reply.hint;
      if (state.root.isConnected && state.tab === "explore" &&
          state.objectId === item.id && reply.view.current_room_id === view.current_room_id) {
        redraw(reply.view);
        document.getElementById("ac-lock-hint")?.focus();
      }
    } else if (hint.isConnected) {
      message.textContent = "A hint is unavailable. Try again.";
    }
  });
  hint.className = "ac-text-button";
  hint.id = "ac-lock-hint";
  form.append(digits, primary("Try combination"), hint, message);
  if (lock.hint) {
    form.append(element("p", "ac-hint", lock.hint));
  }
  form.onsubmit = async event => {
    event.preventDefault();
    const reply = await action("unlock", {puzzle_id: id, code: inputs.map(input => input.value).join("")});
    if (reply) {
      state.locks.delete(id);
      document.getElementById("ac-examine")?.focus();
    } else if (form.isConnected) {
      message.textContent = "The lock stayed shut. Review the clues and try again.";
    }
  };
  el.append(form);
}

function records(view) {
  return [
    ...view.evidence.map(item => ({
      ...item,
      label: item.title,
      type: "evidence",
      origin: view.rooms.find(room => room.id === item.room_id)?.name,
    })),
    ...view.claims.map(item => {
      const name = view.characters.find(person => person.id === item.suspect_id)?.name;
      return {
        ...item,
        label: `${name} · ${item.text.length > 54 ? `${item.text.slice(0, 54)}…` : item.text}`,
        type: "claim",
        origin: name,
      };
    }),
  ];
}

function recordKind(item) {
  return item.type === "evidence" ? "Physical evidence" :
    item.superseded ? "Retracted statement" : "Witness statement";
}

function recordText(item) {
  return item.type === "claim" ? element("blockquote", "ac-statement", item.text) : evidenceText(item);
}

function showCasebook(root, view, action, state, redraw) {
  const items = records(view);
  const book = view.casebook;
  const byId = new Map(items.map(item => [item.id, item]));
  const pinned = book.pinned_ids.map(id => byId.get(id)).filter(Boolean);
  const timeline = state.timeline;
  const visible = timeline ? pinned : items;
  const selected = visible.find(item => item.id === state.recordId) || visible[0];
  const title = heading("Casebook", "ac-book-title");
  const top = element("div", "ac-section-head");
  const modes = element("div", "ac-modes");
  const message = status();
  const switchMode = next => {
    state.timeline = next;
    redraw();
    document.getElementById(next ? "ac-timeline" : "ac-all-records")?.focus();
  };
  for (const [name, id, mode] of [["All records", "ac-all-records", false], ["Your timeline", "ac-timeline", true]]) {
    const control = button(name, () => switchMode(mode));
    control.id = id;
    control.setAttribute("aria-pressed", String(mode === timeline));
    modes.append(control);
  }
  top.append(title, modes);
  const layout = element("div", "ac-book");
  const index = element("div", "ac-book-index");
  const page = element("section", "ac-book-page");
  page.setAttribute("aria-labelledby", "ac-book-record");
  const select = item => {
    state.recordId = item.id;
    if (!visible.includes(item)) state.timeline = false;
    redraw();
    document.getElementById("ac-book-record")?.focus();
  };
  const save = async change => {
    const reply = await action("casebook", {...book, ...change});
    if (!reply && message.isConnected) message.textContent = "The casebook couldn’t save this change. Try again.";
    return reply;
  };

  function list(group, kind, ordered = false) {
    index.append(element("h4", "ac-label", kind));
    const entries = element(ordered ? "ol" : "ul", ordered ? "ac-timeline-list" : "ac-record-list");
    for (const item of group) {
      const entry = node("li");
      const control = button(item.type === "claim" ? item.label : item.title, () => select(item));
      if (selected?.id === item.id) control.setAttribute("aria-current", "true");
      control.append(element("small", "ac-record-kind", recordKind(item)));
      entry.append(control);
      if (ordered && book.notes[item.id]) entry.append(element("p", "ac-timeline-note", book.notes[item.id]));
      entries.append(entry);
    }
    index.append(entries);
  }

  if (timeline) {
    if (pinned.length) list(pinned, "Order of events", true);
    else index.append(node("p", "Pin evidence or a statement to place it on your timeline."));
  } else {
    const evidence = items.filter(item => item.type === "evidence");
    const claims = items.filter(item => item.type === "claim");
    if (evidence.length) list(evidence, "Physical evidence");
    if (claims.length) list(claims, "Testimony");
    if (!items.length) index.append(node("p", "Examined objects and recorded statements will appear here."));
  }

  if (selected) {
    page.append(label([recordKind(selected), selected.origin].filter(Boolean).join(" · ")),
      heading(selected.type === "claim" ? selected.origin : selected.title, "ac-book-record"), recordText(selected));
    const notes = state.noteDrafts;
    const pinIndex = book.pinned_ids.indexOf(selected.id);
    if (!view.result) {
      const controls = element("div", "ac-book-controls");
      const pin = button(pinIndex < 0 ? "Pin to your timeline" : "Unpin from timeline", () => save({
        pinned_ids: pinIndex < 0 ? [...book.pinned_ids, selected.id] :
          book.pinned_ids.filter(id => id !== selected.id),
      }));
      pin.id = "ac-pin";
      controls.append(pin);
      if (timeline) {
        for (const [name, offset] of [["Move earlier", -1], ["Move later", 1]]) {
          const target = pinIndex + offset;
          const move = button(name, () => {
            const order = [...book.pinned_ids];
            [order[pinIndex], order[target]] = [order[target], order[pinIndex]];
            return save({pinned_ids: order});
          });
          move.id = offset < 0 ? "ac-earlier" : "ac-later";
          move.disabled = target < 0 || target >= book.pinned_ids.length;
          controls.append(move);
        }
      }
      page.append(controls);
      const form = element("form", "ac-note-form");
      const note = node("textarea");
      note.id = "ac-note";
      note.maxLength = 500;
      note.rows = 3;
      const savedNote = book.notes[selected.id] || "";
      note.value = notes.get(selected.id) ?? savedNote;
      note.oninput = () => notes.set(selected.id, note.value);
      const saveNote = primary("Save note");
      saveNote.id = "ac-save-note";
      form.append(field("Your note", note), saveNote);
      form.onsubmit = async event => {
        event.preventDefault();
        const value = note.value.trim();
        const next = {...book.notes};
        if (value) next[selected.id] = value;
        else delete next[selected.id];
        notes.delete(selected.id);
        if (!await save({notes: next})) notes.set(selected.id, note.value);
      };
      page.append(form);
    } else if (book.notes[selected.id]) {
      page.append(label("Your note"), element("p", "ac-timeline-note", book.notes[selected.id]));
    }

    const connections = book.links.filter(pair => pair.includes(selected.id));
    const connectedIds = new Set(connections.map(pair => pair.find(id => id !== selected.id)));
    const unlinked = items.filter(item => item.id !== selected.id && !connectedIds.has(item.id));
    if (connections.length || (!view.result && unlinked.length)) {
      const links = element("section", "ac-connections");
      links.append(node("h4", "Your connections"));
      for (const otherId of connectedIds) {
        const other = byId.get(otherId);
        if (!other) continue;
        const row = element("div", "ac-connection");
        const open = button(other.label, () => select(other));
        open.className = "ac-text-button";
        row.append(open);
        if (!view.result) {
          const unlink = button("Remove", () => save({links: book.links.filter(pair =>
            !(pair.includes(selected.id) && pair.includes(otherId)),
          )}));
          unlink.setAttribute("aria-label", `Remove connection to ${other.label}`);
          row.append(unlink);
        }
        links.append(row);
      }
      if (!view.result && unlinked.length) {
        const form = element("form", "ac-connect-form");
        const link = choose(unlinked, "Choose a record");
        link.required = true;
        link.id = "ac-connect";
        form.append(field("Connect to", link), node("button", "Add connection"));
        form.onsubmit = event => {
          event.preventDefault();
          if (link.value) save({links: [...book.links, [selected.id, link.value]]});
        };
        links.append(form);
      }
      page.append(links);
    }
    page.append(message);
  } else {
    const alibiTitle = heading("Your alibi", "ac-book-record");
    page.append(alibiTitle, node("p", view.player_alibi));
  }

  const alibi = element("details", "ac-alibi");
  alibi.append(node("summary", "Your alibi"), node("p", view.player_alibi));
  layout.append(index, page);
  root.append(top, layout);
  if (selected) root.append(alibi);
}

function theoryLabel(view, key, value) {
  const [, , , source] = proofFields.find(([id]) => id === key);
  const item = view[source].find(choice => choice.id === value);
  return item?.label ?? item?.name ?? "";
}

function theorySummary(view, theory, full = false) {
  const summary = element("dl", "ac-theory-summary");
  for (const [key, name] of proofFields) {
    const row = node("div");
    row.append(node("dt", name), node("dd", theoryLabel(view, key, theory[key])));
    if (full) {
      const submitted = view.result.submitted[key];
      row.append(element("small", "ac-finding", submitted === theory[key] ? "Matched your filing" :
        `You filed: ${theoryLabel(view, key, submitted)}`));
    }
    summary.append(row);
  }
  return summary;
}

function showReconstruction(root, view) {
  const epilogue = element("article", "ac-epilogue");
  epilogue.append(photo(sceneFor(view.rooms[0]), "ac-epilogue-art"));
  const account = element("div", "ac-epilogue-account");
  account.append(label("Final record"), heading(view.result.correct ? "Case solved" : "Case closed", "ac-result"),
    node("p", `${view.result.score} of 3 findings matched the reconstruction.`),
    theorySummary(view, view.result.solution, true),
    node("h4", "What happened"), element("p", "ac-reconstruction", view.result.reconstruction));
  epilogue.append(account);
  root.append(epilogue);
}

function proofList(items, type, name, draft) {
  const group = element("fieldset", "ac-proof-list");
  group.append(node("legend", name));
  const matches = items.filter(item => item.type === type);
  if (!matches.length) {
    group.append(node("p", type === "evidence" ? "Examine objects to collect evidence." :
      "Record statements through interviews."));
  }
  for (const item of matches) {
    const row = element("div", "ac-proof-entry");
    const check = node("input");
    check.type = "checkbox";
    check.value = item.id;
    check.checked = draft.has(item.id);
    check.onchange = () => check.checked ? draft.add(item.id) : draft.delete(item.id);
    const citation = node("label");
    const title = node("span", item.label);
    if (item.superseded) title.append(element("small", "ac-record-kind", "Retracted statement"));
    citation.append(check, title);
    const excerpt = node("details");
    excerpt.append(node("summary", "Read"), recordText(item));
    row.append(citation, excerpt);
    group.append(row);
  }
  return {
    group,
    values: () => [...group.querySelectorAll("input:checked")].map(input => input.value),
  };
}

function confirmFiling(root, view, action, body) {
  const confirmation = element("dialog", "ac-confirmation");
  const title = heading("File this accusation?", "ac-confirm-title");
  confirmation.setAttribute("aria-labelledby", title.id);
  const message = status();
  const back = button("Return to filing", () => confirmation.close());
  back.autofocus = true;
  let pending = false;
  const confirm = primary("Confirm accusation", async () => {
    if (pending) return;
    pending = true;
    back.disabled = confirm.disabled = true;
    message.textContent = "Filing your accusation…";
    const reply = await action("accuse", {...body, confirmed: true});
    if (reply?.result) {
      document.getElementById("ac-result")?.focus();
    } else if (confirmation.isConnected) {
      pending = false;
      back.disabled = confirm.disabled = false;
      message.textContent = "The filing didn’t go through. Try again or return to your filing.";
      confirm.focus();
    }
  });
  confirmation.addEventListener("cancel", event => {
    if (pending) event.preventDefault();
  });
  confirmation.onclose = () => {
    confirmation.remove();
    document.getElementById("ac-review")?.focus();
  };
  const controls = element("div", "ac-confirm-controls");
  controls.append(back, confirm);
  confirmation.append(title, node("p", "This ends the investigation and reveals what happened."),
    theorySummary(view, body), node("p", `${body.evidence_ids.length} pieces of evidence · ${body.claim_ids.length} witness statements`),
    controls, message);
  root.append(confirmation);
  confirmation.showModal();
}

function showFiling(root, view, action, state) {
  if (view.result) {
    showReconstruction(root, view);
    return;
  }
  const draft = state.filing;
  const form = element("form", "ac-filing");
  const theory = element("div", "ac-theory");
  const picks = proofFields.map(([id, name, empty, source]) => {
    const select = choose(view[source], empty, draft[id]);
    select.id = `ac-${id}`;
    select.required = true;
    select.onchange = () => { draft[id] = select.value; };
    theory.append(field(name, select));
    return [id, select];
  });
  const items = records(view);
  const evidence = proofList(items, "evidence", "Physical evidence", draft.evidence);
  const statements = proofList(items, "claim", "Witness statements", draft.claims);
  const proof = element("div", "ac-proof");
  proof.append(evidence.group, statements.group);
  const review = primary("Review accusation");
  review.id = "ac-review";
  const message = status();
  form.append(theory, node("h4", "Supporting proof"), proof, review, message);
  form.onsubmit = async event => {
    event.preventDefault();
    const body = Object.fromEntries(picks.map(([key, select]) => [key, select.value]));
    body.evidence_ids = evidence.values();
    body.claim_ids = statements.values();
    if (!body.evidence_ids.length || !body.claim_ids.length) {
      message.textContent = "Select both physical evidence and witness testimony to support your accusation.";
      return;
    }
    Object.assign(draft, body, {evidence: new Set(body.evidence_ids), claims: new Set(body.claim_ids)});
    const reply = await action("accuse", {...body, confirmed: false});
    if (reply && state.root.isConnected && state.tab === "accusation" && !reply.result) {
      confirmFiling(state.root, reply, action, body);
    } else if (!reply && form.isConnected) {
      message.textContent = "The filing couldn’t be prepared. Check your supporting proof or try again.";
    }
  };
  root.append(heading("File an accusation", "ac-filing-title"),
    node("p", "Set out your theory and cite the evidence and testimony that support it."), form);
}

export function renderCaseView(el, view, action, tab) {
  if (!document.getElementById("alibi-case-styles")) {
    const stylesheet = node("link");
    stylesheet.id = "alibi-case-styles";
    stylesheet.rel = "stylesheet";
    stylesheet.href = "/static/v2-case.css";
    document.head.append(stylesheet);
  }

  let state = caseStates.get(el);
  if (state?.sessionId !== view.session_id) {
    state = {
      sessionId: view.session_id, locks: new Map(), noteDrafts: new Map(),
      filing: {evidence: new Set(), claims: new Set()},
    };
    caseStates.set(el, state);
  }
  if (state.roomId !== view.current_room_id) {
    state.roomId = view.current_room_id;
    state.objectId = null;
  }
  const root = element("div", `alibi-case alibi-case-${tab}`);
  state.root = root;
  state.tab = tab;
  const redraw = (updated = view) => renderCaseView(el, updated, action, tab);
  el.replaceChildren(root);
  if (tab === "explore") showRoom(root, view, action, state, redraw);
  else if (tab === "casebook") showCasebook(root, view, action, state, redraw);
  else if (tab === "accusation") showFiling(root, view, action, state);
}
