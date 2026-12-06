// Minimal offline reference renderer for exploration, filing and casebook.
import {button, choose, citations, field, node, references} from "./v2-dom.js";

const roomsWithArt = new Set(["gallery", "library", "security", "study"]);
const drafts = new WeakMap();

function explore(el, view, action) {
  const nav = node("div");
  nav.className = "controls";
  for (const room of view.rooms) {
    const control = button(room.name, () => action("move", {room_id: room.id}));
    control.id = `room-${room.id}`;
    if (room.id === view.current_room_id) control.setAttribute("aria-current", "location");
    nav.append(control);
  }
  const room = view.rooms.find(item => item.id === view.current_room_id);
  el.append(nav, node("h3", room.name), node("p", room.description));
  if (roomsWithArt.has(room.id)) {
    const image = node("img");
    image.src = `/static/assets/case/${room.id}.svg`;
    image.alt = "";
    image.className = "room-art";
    el.append(image);
  }

  for (const item of view.objects.filter(object => object.room_id === room.id)) {
    const box = node("article");
    if (item.unlocked) {
      const control = button(item.name, () => action("inspect", {object_id: item.id}));
      control.id = item.id;
      box.append(control);
      const clue = view.evidence.find(evidence => evidence.object_id === item.id);
      if (clue) box.append(node("h4", clue.title), node("p", clue.text));
    } else {
      const form = node("form");
      const code = node("input");
      code.id = `lock-${item.puzzle_id}`;
      code.inputMode = "numeric";
      code.pattern = "[0-9]{3}";
      code.maxLength = 3;
      code.required = true;
      code.autocomplete = "off";
      const hint = button("Ask for a hint", () => action("hint", {puzzle_id: item.puzzle_id}));
      hint.id = `hint-${item.puzzle_id}`;
      form.append(field(`${item.name} combination`, code), node("button", "Try combination"), hint);
      form.onsubmit = event => {
        event.preventDefault();
        action("unlock", {puzzle_id: item.puzzle_id, code: code.value});
      };
      box.append(form);
    }
    el.append(box);
  }
}

function renderBook(el, view, action) {
  el.append(node("h3", "Casebook"), node("p", view.player_alibi));
  const items = references(view);
  if (!items.length) el.append(node("p", "Collect evidence or record a statement to start your casebook."));
  const pinned = new Set(view.casebook.pinned_ids);
  items.sort((left, right) => Number(pinned.has(right.id)) - Number(pinned.has(left.id)));
  for (const item of items) {
    const box = node("article");
    const note = node("textarea");
    note.value = view.casebook.notes[item.id] || "";
    note.maxLength = 500;
    box.append(node("h4", item.label), node("p", item.text),
      button(pinned.has(item.id) ? "Unpin" : "Pin", () => {
        const pins = new Set(view.casebook.pinned_ids);
        if (pins.has(item.id)) pins.delete(item.id);
        else pins.add(item.id);
        action("casebook", {...view.casebook, pinned_ids: [...pins]});
      }),
      field("Your note", note),
      button("Save note", () => action("casebook", {
        ...view.casebook, notes: {...view.casebook.notes, [item.id]: note.value},
      })));
    const remaining = items.filter(other => other.id !== item.id);
    if (remaining.length) {
      const link = choose(remaining, "Choose a reference");
      box.append(field("Link with", link), button("Save link", () => {
        if (link.value) action("casebook", {...view.casebook, links: [...view.casebook.links, [item.id, link.value]]});
      }));
    }
    for (const pair of view.casebook.links.filter(pair => pair.includes(item.id))) {
      const other = items.find(ref => pair.includes(ref.id) && ref.id !== item.id);
      box.append(button(`Unlink ${other.label}`, () => action("casebook", {
        ...view.casebook, links: view.casebook.links.filter(link => link !== pair),
      })));
    }
    if (view.result) box.querySelectorAll("button, input, select, textarea").forEach(control => { control.disabled = true; });
    el.append(box);
  }
}

function renderAccusation(el, view, action) {
  el.append(node("h3", view.result ? (view.result.correct ? "Case solved" : "Case closed") : "File an accusation"));
  if (view.result) {
    const solution = view.result.solution;
    const culprit = view.characters.find(person => person.id === solution.suspect_id);
    const method = view.methods.find(item => item.id === solution.method_id);
    const motive = view.motives.find(item => item.id === solution.motive_id);
    el.append(node("p", `${view.result.score} of 3 findings supported.`),
      node("p", culprit.name), node("p", method.label), node("p", motive.label),
      node("h4", "Reconstruction"), node("p", view.result.reconstruction));
    return;
  }
  const draft = drafts.get(el)?.session_id === view.session_id ? drafts.get(el) : {};
  const who = choose(view.characters, "Choose a suspect", draft.suspect_id);
  const how = choose(view.methods, "Choose a method", draft.method_id);
  const why = choose(view.motives, "Choose a motive", draft.motive_id);
  who.required = how.required = why.required = true;
  const items = references(view);
  const evidence = citations(items.filter(item => item.type === "evidence"), "Physical evidence", draft.evidence_ids);
  const claims = citations(items.filter(item => item.type === "claim"), "Witness statements", draft.claim_ids);
  const form = node("form");
  form.append(field("Who", who), field("How", how), field("Why", why), evidence.group, claims.group,
    node("button", "Review filing"));
  form.onsubmit = async event => {
    event.preventDefault();
    const body = {suspect_id: who.value, method_id: how.value, motive_id: why.value,
      evidence_ids: evidence.values(), claim_ids: claims.values()};
    drafts.set(el, {...body, session_id: view.session_id});
    const response = await action("accuse", body);
    if (!response) return;
    const confirmation = node("dialog");
    confirmation.append(node("p", "Confirm this filing? It will close the case and reveal the reconstruction."),
      button("Return to filing", () => confirmation.close()),
      button("Confirm accusation", () => {
        confirmation.close();
        action("accuse", {...body, confirmed: true});
      }));
    confirmation.onclose = () => confirmation.remove();
    el.append(confirmation);
    confirmation.showModal();
  };
  el.append(form);
}

export function renderCaseView(el, view, action, tab) {
  if (tab === "explore") explore(el, view, action);
  if (tab === "casebook") renderBook(el, view, action);
  if (tab === "accusation") renderAccusation(el, view, action);
}
