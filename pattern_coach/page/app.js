// Shows what the server recalled. All text is added with textContent, so it can't run as HTML.
const $ = id => document.getElementById(id);
const NEXT = $('next').textContent;
let working = false;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
}

function status(box, kind, text) {
  box.className = 'status ' + kind;
  box.textContent = text;
}

async function call(path, body) {
  let response, data;
  try {
    response = await fetch(path, body && {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
    });
    data = await response.json();
  } catch {
    throw new Error('Pattern Coach is not answering. Check that it is still running.');
  }
  if (!response.ok) throw new Error(data.error || 'Something went wrong. Try again.');
  return data;
}

// One request at a time, with a clock, because answers and saves take a while.
async function work(box, text, task) {
  if (working) return;
  working = true;
  const buttons = document.querySelectorAll('button'), start = Date.now();
  buttons.forEach(b => b.disabled = true);
  // Screen readers skip the clock, or they would read every second aloud.
  const clock = el('span');
  clock.setAttribute('aria-hidden', 'true');
  status(box, 'busy', text);
  box.append(clock);
  const timer = setInterval(() => clock.textContent = ` ${Math.round((Date.now() - start) / 1000)} s`, 1000);
  try {
    status(box, 'done', await task());
  } catch (error) {
    status(box, 'error', error.message);
  } finally {
    clearInterval(timer);
    buttons.forEach(b => b.disabled = false);
    working = false;
  }
}

function card(p) {
  const kind = {attempt_history: 'Your attempt', topic_notes: 'Topic note', feedback: 'Your feedback'}[p.kind];
  const box = el('div', 'item');
  if (p.title) box.append(el('b', '', p.title));
  box.append(el('span', '', p.text), el('small', '', `${kind || 'Stored'}, from “${p.source}”`));
  return box;
}

function ask(question) {
  return work($('askStatus'), 'Recalling from memory. This can take a minute.', async () => {
    $('answer').hidden = true;
    const {answer, passages} = await call('/api/ask', {question});
    // Feedback has no title the answer could name, so it is always shown.
    const first = p => p.named || p.kind === 'feedback';
    const named = passages.filter(first), others = passages.filter(p => !first(p));
    $('asked').textContent = 'You asked: ' + question;
    // The model marks important words with **two stars**. Anything else it writes stays plain text.
    $('reply').replaceChildren(...answer.split('**').map((part, i) => el(i % 2 ? 'b' : 'span', '', part)));
    $('named').replaceChildren(...named.map(card));
    if (!named.length) $('named').append(el('p', 'empty', 'The answer does not name a stored attempt or topic.'));
    $('others').hidden = !others.length;
    $('others').open = false;
    $('others').firstElementChild.textContent = `Also stored in the sources Cognee used (${others.length})`;
    $('others').lastElementChild.replaceChildren(...others.map(card));
    $('answer').hidden = false;
    return '';
  });
}

async function showMemory() {
  const m = await call('/api/memory');
  $('who').textContent = `Learner: ${m.learner} (sample data)`;
  $('topics').replaceChildren(...m.topics.map(t => { const o = el('option'); o.value = t.toLowerCase(); return o; }));
  if (!$('results').children.length) $('results').append(...m.results.map(r => {
    const label = el('label', 'choice'), input = el('input');
    Object.assign(input, {type: 'radio', name: 'result', value: r, required: true});
    label.append(input, r);
    return label;
  }));
  for (const [id, field] of [['question'], ['problem'], ['topic'], ['mistake'], ['help', 'help_that_worked']])
    $(id).maxLength = m.limits[field || id];
  $('history').replaceChildren(...m.attempts.map(a => {
    const row = el('div', 'past');
    row.append(el('span', '', a.problem), el('small', '', `${a.result}, ${a.topic}, ${a.date}`));
    if (a.mistake) row.append(el('p', '', 'Went wrong: ' + a.mistake));
    if (a.help_that_worked) row.append(el('p', '', 'Helped: ' + a.help_that_worked));
    return row;
  }));
  if (!m.attempts.length) $('history').append(el('p', 'empty', 'No attempts yet. Record one, or run the load command to add the sample history.'));
}

$('next').onclick = () => ask(NEXT);
$('askForm').onsubmit = event => {
  event.preventDefault();
  const question = $('question').value.trim();
  if (question) ask(question);
};
$('recordForm').onsubmit = event => {
  event.preventDefault();
  const form = event.target, attempt = Object.fromEntries(new FormData(form));
  work($('recordStatus'), 'Saving to memory. This can take a minute.', async () => {
    const {remembered} = await call('/api/attempts', attempt);
    form.reset();
    await showMemory();
    return 'Remembered: ' + remembered;
  });
};
showMemory().catch(error => $('history').replaceChildren(el('p', 'status error', error.message)));
