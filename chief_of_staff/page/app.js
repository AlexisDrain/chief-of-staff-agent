// Shows what the server recalled. All text is added with textContent, so it can't run as HTML.
const $ = id => document.getElementById(id);
const draftBox = $('draftBox');
const wide = matchMedia('(min-width:900px)');  // the same width as in style.css
const clashDays = new Set();  // days prepared on this page that had a clash
let working = false, domains = [], saved = [], today = '', month = '', dated = {}, weekly = {}, shown = null;  // shown: the day on the page, {date, name}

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
  const buttons = () => document.querySelectorAll('button:not(.card, #theme)'), start = Date.now();
  const seconds = () => `${Math.round((Date.now() - start) / 1000)} s`;
  buttons().forEach(b => b.disabled = true);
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
    buttons().forEach(b => b.disabled = false);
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
  box.append(el('h3', '', c.what), el('p', 'note', 'From your memory'), ...c.passages.map(stored));
  return box;
}

function stored(p) {
  const item = el('div', p.domain === 'correction' ? 'passage correction' : 'passage ' + color(p.domain));
  item.append(el('p', '', p.text), el('small', '', `${p.title} (${p.source})`));
  return item;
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
  $('before-prep').hidden = true;
}

async function prep() {
  const day = shown;
  $('result').hidden = $('draft').hidden = true;
  refresh();  // the stored messages stay up while recalling
  let clash = false;
  const ready = await work($('prepStatus'), `Recalling ${day.name} from memory. This takes about 10 seconds.`, async () => {
    const found = await call('/api/prep', {day: day.date});
    show(found);
    clash = found.clashes.length > 0;
    if (clash) clashDays.add(day.date); else clashDays.delete(day.date);
    refresh();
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
  saved = start.corrections;
  domains = start.domains;
  ({today, dated, weekly} = start);
  $('text').maxLength = start.limit;
  $('corrections').replaceChildren(...start.corrections.map(c => {
    const item = el('li', '', c.text);
    item.append(el('small', '', c.title.split(', ').pop()));
    return item;
  }));
  $('told').hidden = !start.corrections.length;
  if (!shown) choose(later(today, 1));
  if (wide.matches) pick(true, false); else refresh();
}

// A date such as 2026-12-31, some days later. Noon keeps clock changes from moving the day.
function later(date, days) {
  const day = new Date(`${date}T12:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

// The stored sentences about a day. Something weekly counts from today on.
function notes(date) {
  const weekday = (new Date(`${date}T12:00Z`).getUTCDay() + 6) % 7;  // Monday is 0
  return [...(dated[date] || []), ...(date >= today && weekly[weekday] || [])];
}

function amount(date) {
  const count = notes(date).length;
  return (count ? `${count} note${count > 1 ? 's' : ''}` : 'Nothing in memory') + (clashDays.has(date) ? ', clash found' : '');
}

// What memory says about a day, below the month.
function peek(date) {
  const name = new Date(`${date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'long', month: 'short', day: 'numeric'});
  const found = notes(date), more = found.length - 3;
  $('peek').replaceChildren(el('b', '', `${name}: ${amount(date)}`), ...found.slice(0, 3).map(p => el('p', '', p.text)),
    ...(more > 0 ? [el('p', '', `and ${more} more`)] : []));
}

// Six weeks from a Sunday, so the calendar keeps its height.
function drawMonth(date) {
  month = date.slice(0, 8) + '01';
  const first = later(month, -new Date(`${month}T12:00Z`).getUTCDay());
  $('monthName').textContent = new Date(`${month}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', month: 'long', year: 'numeric'});
  $('month').replaceChildren(...Array.from({length: 42}, (_, i) => {
    const day = later(first, i), box = el('button', '', String(+day.slice(8))), dots = el('span', 'dots');
    box.type = 'button';
    box.disabled = working;
    box.dataset.date = day;
    box.classList.toggle('away', day.slice(0, 7) !== month.slice(0, 7));
    box.classList.toggle('today', day === today);
    box.classList.toggle('chosen', day === shown.date);
    box.classList.toggle('clashes', clashDays.has(day));
    const count = notes(day).length;  // 1 to 2, 3 to 4, 5 or more
    dots.append(...Array.from({length: Math.min(3, Math.ceil(count / 2))}, () => el('i')));
    box.append(dots);
    box.setAttribute('aria-label', `${new Date(`${day}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', dateStyle: 'full'})}, ${amount(day)}`);
    box.onclick = () => { choose(day); pick(false); };
    box.onmouseenter = box.onfocus = () => peek(day);
    return box;
  }));
}

// Draws the day's messages and the calendar again: the day or what is known about it has changed.
function refresh() {
  const found = notes(shown.date);
  $('notes').replaceChildren(...found.map(stored));
  $('before-prep').hidden = !found.length || !$('result').hidden;
  if ($('picker').hidden) return;
  drawMonth(shown.date);
  peek(shown.date);
}

// Opens or closes the calendar below the date. On a wide screen it is always open.
function pick(on, focus = true) {
  $('picker').hidden = !on && !wide.matches;
  $('dateText').setAttribute('aria-expanded', !$('picker').hidden);
  $('picker').style.top = wide.matches ? '' : `${$('dateText').getBoundingClientRect().bottom - document.querySelector('main').getBoundingClientRect().top + 6}px`;
  refresh();
  if (focus) (!$('picker').hidden ? document.querySelector('#month .chosen') : $('dateText')).focus();
}

// Goes to a day. What was recalled for another day leaves the page.
function choose(date) {
  const say = parts => new Date(`${date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', ...parts});
  const near = {[today]: ' · Today', [later(today, 1)]: ' · Tomorrow'}[date] || '';
  shown = {date, name: say({weekday: 'long'})};
  $('dayName').textContent = shown.name;
  $('dateText').textContent = say({month: 'short', day: 'numeric', year: 'numeric'}) + near;
  $('prep').textContent = `Prep me for ${shown.name}`;
  $('result').hidden = true;
  status($('prepStatus'), '', '');
  refresh();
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
$('dateText').onclick = () => pick(wide.matches || $('picker').hidden);
$('month').onmouseleave = () => peek(shown.date);
wide.onchange = () => pick(false, false);
$('monthBefore').onclick = () => drawMonth(later(month, -1));
$('monthAfter').onclick = () => drawMonth(later(month, 31));
$('picker').onkeydown = event => {
  if (event.key === 'Escape') return pick(false);
  const step = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7}[event.key];
  const from = event.target.dataset.date;
  if (!step || !from) return;
  event.preventDefault();
  const to = later(from, step);
  if (to.slice(0, 7) !== month.slice(0, 7)) drawMonth(to);
  document.querySelector(`#month [data-date="${to}"]`).focus();
};
document.addEventListener('pointerdown', event => {
  if (!wide.matches && !$('picker').hidden && !$('picker').contains(event.target) && event.target !== $('dateText')) pick(false, false);
});
$('prepForm').onsubmit = event => {
  event.preventDefault();
  if (shown) prep();
};
$('correctForm').onsubmit = event => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (text) add(text);
};
// "Next Friday" can mean two days. The server saves nothing until the user picks one.
function ask(text, choices) {
  const box = $('correctStatus');
  const when = c => new Date(`${c.date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric'});
  status(box, 'done', `Did you mean ${choices.map(when).join(' or ')}? `);
  for (const c of choices) {
    const button = el('button', '', when(c));
    button.type = 'button';
    button.onclick = () => add(`${text} (${c.name} ${c.date})`);
    box.append(button, ' ');
  }
}
async function add(text) {
  let day = null, choices = [];
  const saved = await work($('correctStatus'), 'Adding it to memory. This takes about 10 seconds.', async () => {
    const answer = await call('/api/corrections', {text});
    if (answer.choices.length) {
      choices = answer.choices;
      return '';
    }
    day = answer.day;
    clashDays.clear();  // it may have changed any day
    $('correctForm').reset();
    await showStart();
    // What is on the page was recalled before this was known.
    $('result').hidden = true;
    status($('prepStatus'), '', '');
    return day ? `Remembered: “${answer.remembered}”, saved as ${answer.domain}`
      : 'Remembered, but I could not tell which day you mean, so it will not appear on any day. If it is for one day, add it again with a date like 2026-12-31.';
  });
  if (saved && choices.length) ask(text, choices);
  if (!saved || !day) return;
  // Show the day it is about, so the new item or the change is visible right away.
  choose(day.date);
  $('prepForm').scrollIntoView({block: 'nearest'});
  prep();
}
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
// Another app can add something through MCP. Looking is free, so the open page checks by itself.
setInterval(async () => {
  if (working || document.hidden || !shown) return;
  let start;
  try { start = await call('/api/start'); } catch { return; }
  const key = c => c.title + c.text, before = new Set(saved.map(key));
  const added = start.corrections.filter(c => !before.has(key(c)));
  // Something else may have started meanwhile. Then the next check finds it.
  if (working || (!added.length && start.corrections.length === saved.length)) return;
  clashDays.clear();
  await showStart();
  const date = added.length && added[0].text.match(/\d{4}-\d\d-\d\d/);
  choose(date ? date[0] : shown.date);
  status($('prepStatus'), 'done', added.length
    ? `New from another app: “${added[0].text}”. Prep the day to see it.` : 'Memory has changed. Prep the day again.');
}, 3000);
showStart().catch(error => status($('prepStatus'), 'error', error.message));
