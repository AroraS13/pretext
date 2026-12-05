const interviews = new WeakMap();
const evidenceLimit = 8;

const openingQuestions = {
  curator: 'Who had access to the display case?',
  collector: 'What brought you to the manor tonight?',
  butler: 'What did you notice in the corridor?',
  investor: 'When did you last see the artifact?',
};

const tones = {
  neutral: 'Matter-of-fact',
  guarded: 'Guarded',
  defensive: 'Defensive',
  cooperative: 'Cooperative',
};

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(label, className) {
  const control = element('button', className, label);
  control.type = 'button';
  return control;
}

function renderHistory(container, history, character) {
  container.append(element('h3', '', 'Recorded testimony'));
  if (!history.length) {
    container.append(element('p', 'iv-muted', `No testimony recorded for ${character.name} yet.`));
    return;
  }

  const entries = element('ol', 'iv-history');
  for (const testimony of history) {
    const entry = element('li', 'iv-entry');
    const tone = Object.hasOwn(tones, testimony.tone) ? tones[testimony.tone] : tones.neutral;
    const responseLabel = testimony.testimony_id ? `Statement recorded · ${tone}` : tone;
    entry.append(
      element('p', 'iv-speaker', 'Detective'),
      element('p', 'iv-dialogue', testimony.question),
      element('p', 'iv-speaker', `${character.name} · ${responseLabel}`),
      element('p', 'iv-dialogue', testimony.response),
    );
    entries.append(entry);
  }
  container.append(entries);
}

export function renderInterrogation(el, view, action) {
  el.classList.add('iv-panel');
  const title = element('h2', 'iv-title', 'Interrogation');
  el.replaceChildren(title);

  if (!view || !view.characters.length) {
    interviews.delete(el);
    el.append(element('p', 'iv-muted', 'Start an investigation to interview suspects.'));
    return;
  }

  let state = interviews.get(el);
  if (state?.sessionId !== view.session_id) {
    state = {
      sessionId: view.session_id,
      suspectId: view.characters[0].id,
      question: '',
      evidence: new Set(),
      pending: false,
      error: '',
    };
    interviews.set(el, state);
  }

  const character = view.characters.find(({ id }) => id === state.suspectId) ?? view.characters[0];
  state.suspectId = character.id;
  const closed = Boolean(view.result);
  const history = view.testimony.filter(({ suspect_id }) => suspect_id === character.id);
  const suspects = element('div', 'iv-suspects');
  suspects.setAttribute('role', 'group');
  suspects.setAttribute('aria-label', 'Suspects');
  const suspectControls = view.characters.map((suspect, index) => {
    const control = button('', 'iv-suspect');
    control.setAttribute('aria-pressed', String(suspect.id === character.id));
    control.append(
      element('span', 'iv-name', suspect.name),
      element('span', 'iv-role', suspect.role),
    );
    control.addEventListener('click', () => {
      if (suspect.id === character.id) return;
      state.suspectId = suspect.id;
      state.question = '';
      state.evidence.clear();
      state.error = '';
      renderInterrogation(el, view, action);
      el.querySelectorAll('.iv-suspect')[index].focus();
    });
    suspects.append(control);
    return control;
  });
  el.append(suspects);

  const profile = element('div', 'iv-profile');
  profile.append(
    element('h3', '', character.name),
    element('p', 'iv-muted', character.personality),
  );
  el.append(profile);

  const form = element('form', 'iv-form');
  const questionLabel = element('label', 'iv-question-label', 'Your question');
  const question = element('textarea', 'iv-question');
  question.maxLength = 500;
  question.rows = 2;
  questionLabel.append(question);

  const prompts = element('div', 'iv-prompts');
  const questions = [
    openingQuestions[character.id] ?? 'What can you tell me about tonight?',
    'Where were you when the artifact went missing?',
  ];
  if (history.length) questions.push('Is there anything you want to add to your statement?');
  const promptControls = questions.map((prompt) => {
    const control = button(prompt, 'iv-prompt');
    control.addEventListener('click', () => {
      state.question = prompt;
      state.error = '';
      state.refresh();
      question.focus();
    });
    prompts.append(control);
    return control;
  });
  form.append(questionLabel, prompts);

  const clues = element('fieldset', 'iv-clues');
  const legend = element('legend', '', 'Collected evidence');
  clues.append(legend);
  const evidenceControls = new Map();
  for (const evidence of view.evidence) {
    const label = element('label', 'iv-clue');
    const checkbox = element('input');
    checkbox.type = 'checkbox';
    checkbox.addEventListener('change', () => {
      if (checkbox.checked && state.evidence.size < evidenceLimit) state.evidence.add(evidence.id);
      else state.evidence.delete(evidence.id);
      state.error = '';
      state.refresh();
    });
    evidenceControls.set(evidence.id, checkbox);
    label.append(checkbox, element('span', '', evidence.title));
    clues.append(label);
  }
  if (!view.evidence.length) {
    clues.append(element('p', 'iv-muted', 'Evidence you discover will appear here.'));
  }
  for (const id of state.evidence) {
    if (!evidenceControls.has(id)) state.evidence.delete(id);
  }

  const ask = button('Ask question', 'iv-ask');
  ask.type = 'submit';
  const confront = button('Confront with evidence', 'iv-confront');
  const controls = element('div', 'iv-actions');
  controls.append(ask, confront);
  const status = element('p', 'iv-status');
  status.setAttribute('role', 'status');
  form.append(clues, controls, status);
  el.append(form);

  const testimony = element('div', 'iv-transcript');
  renderHistory(testimony, history, character);
  el.append(testimony);

  state.refresh = () => {
    const blocked = closed || state.pending;
    for (const control of suspectControls) control.disabled = state.pending;
    question.disabled = blocked;
    if (question.value !== state.question) question.value = state.question;
    for (const control of promptControls) control.disabled = blocked;
    for (const [id, checkbox] of evidenceControls) {
      checkbox.checked = state.evidence.has(id);
      checkbox.disabled = blocked || (!checkbox.checked && state.evidence.size >= evidenceLimit);
    }
    ask.disabled = blocked || !state.question.trim();
    confront.disabled = blocked || !state.evidence.size;
    const message = closed ? 'Case closed. You can still review recorded testimony.'
      : state.pending ? `Waiting for ${character.name} to answer…`
      : state.error;
    if (status.textContent !== message) status.textContent = message;
    status.classList.toggle('iv-error', Boolean(state.error) && !blocked);
  };
  state.refresh();

  question.addEventListener('input', () => {
    state.question = question.value;
    state.error = '';
    state.refresh();
  });

  async function submit(presentEvidence) {
    if (closed || state.pending) return;
    const presentedEvidence = presentEvidence ? [...state.evidence] : [];
    if (presentEvidence && !presentedEvidence.length) return;
    const prompt = state.question.trim() || (presentEvidence ? 'What can you tell me about this evidence?' : '');
    if (!prompt) return;

    state.error = '';
    state.pending = true;
    state.refresh();
    try {
      const nextView = await action('interrogate', {
        suspect_id: character.id,
        question: prompt,
        presented_evidence_ids: presentedEvidence,
      });
      if (!nextView) {
        // The shell reports specific errors and returns no view on failure or when busy.
        state.error = 'The interview did not complete. Try again.';
      } else {
        state.question = '';
        if (presentEvidence) state.evidence.clear();
      }
    } catch {
      state.error = 'The interview did not complete. Try again.';
    } finally {
      state.pending = false;
      if (interviews.get(el) === state) state.refresh();
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    void submit(false);
  });
  confront.addEventListener('click', () => void submit(true));
}
