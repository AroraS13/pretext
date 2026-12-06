export function node(tag, value) {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = value;
  return el;
}

export function button(text, click) {
  const el = node("button", text);
  el.type = "button";
  el.onclick = click;
  return el;
}

export function field(text, control) {
  const label = node("label", text);
  label.append(control);
  return label;
}

export function choose(items, empty, selected = "") {
  const control = node("select");
  for (const [value, label] of [["", empty], ...items.map(item => [item.id, item.label ?? item.name])]) {
    const option = node("option", label);
    option.value = value;
    control.append(option);
  }
  control.value = selected;
  return control;
}

export function references(view) {
  return [
    ...view.evidence.map(item => ({id: item.id, label: item.title, type: "evidence", text: item.text})),
    ...view.claims.map(item => ({
      id: item.id, type: "claim", text: item.text,
      label: `${view.characters.find(person => person.id === item.suspect_id).name} · ${item.text.slice(0, 55)}${item.superseded ? " (retracted)" : ""}`,
    })),
  ];
}

export function citations(items, title, selected = []) {
  const group = node("fieldset");
  group.append(node("legend", title));
  if (!items.length) group.append(node("p", "No references recorded yet."));
  for (const item of items) {
    const check = node("input");
    check.type = "checkbox";
    check.value = item.id;
    check.checked = selected.includes(item.id);
    group.append(field(item.label, check));
  }
  return {group, values: () => [...group.querySelectorAll("input:checked")].map(input => input.value)};
}
