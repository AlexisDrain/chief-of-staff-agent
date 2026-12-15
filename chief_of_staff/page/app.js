// Shows what the server recalled. All text is added with textContent, so it can't run as HTML.
const $ = id => document.getElementById(id);
const draftBox = $('draftBox');
let working = false, domains = [], today = '', shown = null;  // shown: the day on the page, {date, name}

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
  const buttons = document.querySelectorAll('button:not(.card, #theme), #pick'), start = Date.now();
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
  const box = el('button', `card ${color(c.domain)} ${c.kind}${c.start ? '' : ' unknown'}`);
  box.type = 'button';
  box.append(el('b', '', c.what));
  // The start is on the line of time. Cards that share a row can start at different times.
  const rest = clashing || !c.start ? when(c) : c.kind === 'task' ? 'Due' : c.end && `Until ${clock(c.end)}`;
  if (rest) box.append(el('small', '', rest));
  if (c.waiting) box.append(el('small', '', `${c.waiting} is waiting`));
  box.append(el('small', '', title(c.domain)), el('small', 'toggle'));
  return box;
}

// What is stored about one commitment, shown with the card it belongs to.
function source(c) {
  const box = el('div', color(c.domain));
  box.append(el('h3', '', c.what), el('p', 'note', 'From your memory'), ...c.passages.map(p => {
    const item = el('div', p.domain === 'correction' ? 'passage correction' : 'passage ' + color(p.domain));
    item.append(el('p', '', p.text), el('small', '', `${p.title} (${p.source})`));
    return item;
  }));
  return box;
}

// Opens one row and closes the others. The card that was clicked stays where it is on screen.
function open(row, clicked) {
  const before = clicked && clicked.getBoundingClientRect().top;
  for (const line of $('timeline').children) {
    const on = line === row;
    line.classList.toggle('open', on);
    line.lastElementChild.hidden = !on;
    for (const box of line.querySelectorAll('.card')) {
      box.setAttribute('aria-expanded', on);
      box.lastElementChild.textContent = on ? 'Hide source' : 'Show source';
    }
  }
  if (clicked) scrollBy(0, clicked.getBoundingClientRect().top - before);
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
    const slot = el('div', 'slot'), cards = el('div', 'cards'), panel = el('div', 'panel');
    const time = el('span', 'time', c.start ? clock(c.start) : '?');
    if (!c.start) time.setAttribute('aria-hidden', 'true');
    cards.append(...row.map(n => card(commitments[n], row.length > 1)));
    for (const box of cards.children) box.onclick = () => open(line.classList.contains('open') ? null : line, box);
    slot.append(time, cards);
    panel.append(...row.map(n => source(commitments[n])));
    // The message is about the first clash, so it belongs to that row.
    if (clashes.length && row.includes(clashes[0][0])) panel.append(draftBox);
    line.append(slot, panel);
    return line;
  }).filter(Boolean);
}

function legend(commitments) {
  const used = new Set(commitments.map(c => c.domain));
  return [...domains, 'other'].filter(d => used.has(d)).map(d => el('li', color(d), title(d)));
}

function show(prep) {
  const {commitments, clashes} = prep;
  const unknown = commitments.filter(c => !c.start && c.kind === 'event');
  $('verdict').textContent = !commitments.length ? 'Nothing in memory for this day.'
    : clashes.length ? ''
    : 'No clash between the times I know' + (unknown.length ? `, but ${unknown.length} time${unknown.length > 1 ? 's are' : ' is'} missing.` : '.');
  $('verdict').hidden = !$('verdict').textContent;
  $('result').append(draftBox);  // out of the old timeline before that is replaced
  draftBox.hidden = !clashes.length;
  const rows = timeline(commitments, clashes);
  $('timeline').replaceChildren(...rows);
  $('timeline').style.setProperty('--rows', rows.length);
  open(rows.find(row => row.contains(draftBox)));
  $('calendar').hidden = !commitments.length;
  $('calendar').href = `/calendar.ics?day=${shown.date}`;
  $('legend').replaceChildren(...legend(commitments));
  $('notices').replaceChildren(
    ...unknown.map(c => el('li', '', `I don't know the time of “${c.what}”, so I can't check it for clashes. If you know it, tell me under “Add something”.`)),
    ...commitments.filter(c => c.unconfirmed).map(c => el('li', '', `${c.unconfirmed} for “${c.what}” is not in your stored words, so I left it out.`)),
    ...(prep.unsupported ? [el('li', '', `I left out ${prep.unsupported} item(s) that no stored words back up.`)] : []));
  $('clash').hidden = !clashes.length;
  $('clashes').replaceChildren(...clashes.map(([a, b]) => {
    const line = el('p');
    line.append(el('b', '', commitments[a].what), ` (${when(commitments[a])}) overlaps `,
      el('b', '', commitments[b].what), ` (${when(commitments[b])}).`);
    return line;
  }));
  $('result').hidden = false;
}

async function prep() {
  const day = shown;
  $('result').hidden = $('draft').hidden = true;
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
  today = start.today;
  $('text').maxLength = start.limit;
  $('corrections').replaceChildren(...start.corrections.map(c => {
    const item = el('li', '', c.text);
    item.append(el('small', '', c.title.split(', ').pop()));
    return item;
  }));
  $('told').hidden = !start.corrections.length;
  if (!shown) choose(later(today, 1));
}

// A date such as 2026-12-31, some days later. Noon keeps clock changes from moving the day.
function later(date, days) {
  const day = new Date(`${date}T12:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

// Goes to a day. What was recalled for another day leaves the page.
function choose(date) {
  const say = parts => new Date(`${date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', ...parts});
  const near = {[today]: ' · Today', [later(today, 1)]: ' · Tomorrow'}[date] || '';
  shown = {date, name: say({weekday: 'long'})};
  $('pick').value = date;
  $('dayName').textContent = shown.name;
  $('dateText').textContent = say({month: 'short', day: 'numeric', year: 'numeric'}) + near;
  $('prep').textContent = `Prep me for ${shown.name}`;
  $('result').hidden = true;
  status($('prepStatus'), '', '');
}

$('goToClash').onclick = () => {
  const row = draftBox.closest('li');
  open(row);
  row.scrollIntoView();
  row.querySelector('.card').focus({preventScroll: true});
};
$('addHere').onclick = () => {
  if (!$('text').value.trim()) $('text').value = `On ${shown.name} ${shown.date}: `;
  $('correct').scrollIntoView({block: 'nearest'});
  $('text').focus({preventScroll: true});
};
$('before').onclick = () => choose(later(shown.date, -1));
$('after').onclick = () => choose(later(shown.date, 1));
$('pick').onchange = () => choose($('pick').value || shown.date);
$('pick').onclick = () => $('pick').showPicker?.();
$('prepForm').onsubmit = event => {
  event.preventDefault();
  if (shown) prep();
};
$('correctForm').onsubmit = async event => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (!text) return;
  let day = null;
  const saved = await work($('correctStatus'), 'Adding it to memory. This takes about 10 seconds.', async () => {
    const answer = await call('/api/corrections', {text});
    day = answer.day;
    event.target.reset();
    await showStart();
    // What is on the page was recalled before this was known.
    $('result').hidden = true;
    status($('prepStatus'), '', '');
    return day ? `Remembered: “${answer.remembered}”`
      : 'Remembered, but I could not tell which day you mean. If it is for one day, add it again with a date like 2026-12-31.';
  });
  if (!saved || !day) return;
  // Show the day it is about, so the new item or the change is visible right away.
  choose(day.date);
  $('prepForm').scrollIntoView({block: 'nearest'});
  prep();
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
function theme(name) {
  document.documentElement.dataset.theme = name;
  $('theme').textContent = name === 'light' ? 'Dark mode' : 'Light mode';  // what a click gives
}
$('theme').onclick = () => {
  const name = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
  theme(name);
  localStorage.setItem('theme', name);
};
theme(localStorage.getItem('theme') === 'light' ? 'light' : 'dark');
// Opens the device's own share window, where the user picks a messaging app and sends it there.
$('share').hidden = !navigator.share;
$('share').onclick = () => navigator.share({text: $('message').textContent}).catch(() => {});
showStart().catch(error => status($('prepStatus'), 'error', error.message));
