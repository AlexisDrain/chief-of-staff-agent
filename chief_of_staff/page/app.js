// Shows what the server recalled. All text is added with textContent, so it can't run as HTML.
const $ = id => document.getElementById(id);
let working = false, domains = [], shown = null;  // shown: the day on the page, {date, name}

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
    throw new Error('Chief of Staff is not answering. Check that it is still running.');
  }
  if (!response.ok) throw new Error(data.error || 'Something went wrong. Try again.');
  return data;
}

// One request at a time, with a clock, because recalling and saving take a while.
async function work(box, text, task) {
  if (working) return false;
  working = true;
  const buttons = document.querySelectorAll('button, #days input'), start = Date.now();
  const seconds = () => `${Math.round((Date.now() - start) / 1000)} s`;
  buttons.forEach(b => b.disabled = true);
  // Screen readers skip the clock, or they would read every second aloud.
  const clock = el('span');
  clock.setAttribute('aria-hidden', 'true');
  status(box, 'busy', text);
  box.append(clock);
  const timer = setInterval(() => clock.textContent = ' ' + seconds(), 1000);
  try {
    const done = await task();
    status(box, 'done', done && `${done} (${seconds()})`);
    return true;
  } catch (error) {
    status(box, 'error', error.message);
    return false;
  } finally {
    clearInterval(timer);
    buttons.forEach(b => b.disabled = false);
    working = false;
  }
}

function clock(text) {
  const [hour, minute] = text.split(':').map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`;
}

function when(c) {
  if (!c.start) return 'Time unknown';
  return (c.kind === 'task' ? 'Due by ' : '') + clock(c.start) + (c.end ? ` to ${clock(c.end)}` : '');
}

// Every part of life has its own color, in the order the server lists them.
function color(domain) {
  return domains.includes(domain) ? `c${domains.indexOf(domain) % 6}` : 'c-other';
}

function title(domain) {
  return domain[0].toUpperCase() + domain.slice(1);
}

function card(c, clashing) {
  const box = el('div', `card ${color(c.domain)} ${c.kind}${c.start ? '' : ' unknown'}`);
  box.append(el('b', '', c.what));
  // The start is on the line of time. Cards that share a row can start at different times.
  const rest = clashing || !c.start ? when(c) : c.kind === 'task' ? 'Due' : c.end && `Until ${clock(c.end)}`;
  if (rest) box.append(el('small', '', rest));
  if (c.waiting) box.append(el('small', '', `${c.waiting} is waiting`));
  box.append(el('small', 'domain', title(c.domain)));
  return box;
}

// One line of time for the whole day. Commitments that clash, directly or through another, share a row.
function timeline(commitments, clashes) {
  const done = new Set();
  return commitments.map((c, i) => {
    if (done.has(i)) return null;
    const row = [i];
    for (const n of row) for (const pair of clashes) if (pair.includes(n))
      row.push(...pair.filter(other => !row.includes(other)));
    row.forEach(n => done.add(n));
    const line = el('li', row.length > 1 ? 'clashing' : '');
    const time = el('span', 'time', c.start ? clock(c.start) : '?'), cards = el('div', 'cards');
    if (!c.start) time.setAttribute('aria-hidden', 'true');
    cards.append(...row.map(n => card(commitments[n], row.length > 1)));
    line.append(time, cards);
    return line;
  }).filter(Boolean);
}

function legend(commitments) {
  const used = new Set(commitments.map(c => c.domain));
  return [...domains, 'other'].filter(d => used.has(d)).map(d => el('li', color(d), title(d)));
}

function memory(c, open) {
  const box = el('details');
  box.open = open;
  box.append(el('summary', '', c.what), ...c.passages.map(p => {
    const item = el('div', 'passage ' + (p.domain === 'correction' ? 'correction' : color(p.domain)));
    item.append(el('p', '', p.text), el('small', '', `${p.title} (${p.source})`));
    return item;
  }));
  return box;
}

function show(prep) {
  const {commitments, clashes} = prep, clashing = new Set(clashes.flat());
  const unknown = commitments.filter(c => !c.start && c.kind === 'event');
  $('dayTitle').textContent = `${shown.name}, ${shown.date}`;
  $('verdict').textContent = !commitments.length ? 'Nothing in memory for this day.'
    : clashes.length ? ''
    : 'No clash between the times I know' + (unknown.length ? `, but ${unknown.length} time${unknown.length > 1 ? 's are' : ' is'} missing.` : '.');
  $('verdict').hidden = !$('verdict').textContent;
  $('timeline').replaceChildren(...timeline(commitments, clashes));
  $('legend').replaceChildren(...legend(commitments));
  $('notices').replaceChildren(
    ...unknown.map(c => el('li', '', `I don't know the time of “${c.what}”, so I can't check it for clashes. If you know it, tell me under “Put something right”.`)),
    ...commitments.filter(c => c.unconfirmed).map(c => el('li', '', `${c.unconfirmed} for “${c.what}” is not in your stored words, so I left it out.`)),
    ...(prep.unsupported ? [el('li', '', `I left out ${prep.unsupported} item(s) that no stored words back up.`)] : []));
  $('clash').hidden = !clashes.length;
  $('clashes').replaceChildren(...clashes.map(([a, b]) => {
    const line = el('p');
    line.append(el('b', '', commitments[a].what), ` (${when(commitments[a])}) overlaps `,
      el('b', '', commitments[b].what), ` (${when(commitments[b])}).`);
    return line;
  }));
  const order = commitments.map((c, i) => i).sort((a, b) => clashing.has(b) - clashing.has(a));
  $('memory').replaceChildren(...order.map(i => memory(commitments[i], clashing.has(i))));
  $('memory').parentElement.hidden = !commitments.length;
  $('result').hidden = false;
}

async function prep(day) {
  $('result').hidden = $('draft').hidden = true;
  shown = day;
  let clash = false;
  const ready = await work($('prepStatus'), `Recalling ${day.name} from memory. This takes about 10 seconds.`, async () => {
    const found = await call('/api/prep', {day: day.date});
    show(found);
    clash = found.clashes.length > 0;
    return 'Recalled';
  });
  if (!ready || !clash) return;
  // The clash is on screen already, the draft follows.
  await work($('draftStatus'), 'Writing a message.', async () => {
    const draft = await call('/api/draft', {day: day.date});
    $('to').textContent = 'To ' + draft.to;
    $('message').textContent = draft.message;
    $('draftWarning').hidden = !draft.overlaps.length;
    $('draftWarning').textContent = `Check the suggested time: it overlaps ${draft.overlaps.join(' and ')}.`;
    $('draft').hidden = false;
    return '';
  });
}

async function showStart() {
  const start = await call('/api/start');
  domains = start.domains;
  if (!$('days').children.length) $('days').append(...start.days.map((day, i) => {
    const label = el('label'), input = el('input');
    Object.assign(input, {type: 'radio', name: 'day', value: day.date, checked: i === 1});
    input.day = day;
    label.append(input, el('span', '', day.name.slice(0, 3)), el('b', '', String(+day.date.slice(8))));
    input.setAttribute('aria-label', `${day.name} ${day.date}`);
    return label;
  }));
  $('text').maxLength = start.limit;
  $('corrections').replaceChildren(...start.corrections.map(c => {
    const item = el('li', '', c.text);
    item.append(el('small', '', c.title.split(', ').pop()));
    return item;
  }));
  $('told').hidden = !start.corrections.length;
  label();
}

function label() {
  $('prep').textContent = `Prep me for ${document.querySelector('#days input:checked').day.name}`;
}

$('days').onchange = label;
$('prepForm').onsubmit = event => {
  event.preventDefault();
  const chosen = document.querySelector('#days input:checked');
  if (chosen) prep(chosen.day);
};
$('correctForm').onsubmit = async event => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (!text) return;
  const saved = await work($('correctStatus'), 'Adding it to memory. This takes about 10 seconds.', async () => {
    await call('/api/corrections', {text});
    event.target.reset();
    await showStart();
    // What is on the page was recalled before this was known.
    $('result').hidden = true;
    status($('prepStatus'), '', '');
    return 'Remembered';
  });
  if (saved) $('prep').focus();
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('message').textContent);
    $('copy').textContent = 'Copied';
    setTimeout(() => $('copy').textContent = 'Copy message', 2000);
  } catch {
    getSelection().selectAllChildren($('message'));  // ready for Ctrl+C
  }
};
showStart().catch(error => status($('prepStatus'), 'error', error.message));
