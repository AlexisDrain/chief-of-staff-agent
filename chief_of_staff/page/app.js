// Shows what the server recalled. All text is added with textContent, so it can't run as HTML.
const $ = id => document.getElementById(id);
const draftBox = $('draftBox');
const wide = matchMedia('(min-width:900px)');  // the same width as in style.css
const clashDays = new Map();  // days prepared on this page that had a clash, with how many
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
  const buttons = () => document.querySelectorAll('button:not(.card, .node, #theme)'), start = Date.now();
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

// The day in Cognee's graph: its times in order, what is linked to them, then the rest. No model.
let drawn = null, chosen = '';
let lastPrep = null, person = null;  // person: the name whose links are shown across all days, or null
let known = new Set();  // the people and places in the graph on the page, for titled()
const SVG = 'http://www.w3.org/2000/svg';

function timeName(label) {  // "2026-12-17 15:00:00/2026-12-17 15:45:00", or only a date
  const times = label.split('/').map(t => t.slice(11, 16)).filter(Boolean).map(clock);
  return times.join(' to ') || 'no set time';
}

// The links behind the clash. Cognee may know a time only as "always 3pm on Thursdays", which is no
// date it can link. Then the time our own check found is added as a link, and marked as ours.
function clashLinks(graph, prep) {
  const found = new Set();
  const words = text => text.toLowerCase().match(/\p{L}{4,}/gu) || [];
  const times = new Set(graph.nodes.filter(n => n.column === 'time').map(n => n.id));
  const start = id => graph.nodes.find(n => n.id === id).label.slice(11, 16);
  for (const [a, b] of prep ? prep.clashes : []) {
    const pair = [a, b].map(i => prep.commitments[i]).map(c => {
      const score = n => words(n.label).filter(w => words(c.what).includes(w)).length;
      const plan = graph.nodes.filter(n => n.column === 'plan' && score(n)).sort((x, y) => score(y) - score(x))[0];
      const link = plan && graph.edges.find(e => [e.source, e.target].includes(plan.id)
        && [e.source, e.target].some(id => times.has(id) && start(id) === c.start));
      return {c, plan, link, time: link && [link.source, link.target].find(id => times.has(id))};
    });
    for (const [one, other] of [pair, [...pair].reverse()]) {
      if (one.link) found.add(one.link);
      else if (one.plan && other.time) {
        const link = {source: one.plan.id, target: other.time, label: `(${when(one.c)}, found by the time check) overlaps`, ours: true};
        graph.edges.push(link);
        found.add(link);
      }
    }
  }
  return found;
}

async function drawGraph(prep) {
  lastPrep = prep;
  person = null;
  const day = shown.date;
  let graph;
  try { graph = await call(`/api/graph?day=${day}`); } catch { graph = {nodes: [], edges: []}; }
  if (day !== shown.date || person) return;  // the user went on to another day or a person
  $('graphTitle').textContent = 'How your memory connects this day';
  $('graphNote').hidden = false;
  $('personSummary').hidden = $('waiting').hidden = $('back').hidden = true;
  render(graph, clashLinks(graph, prep));
}

// Everything one person is linked to, on any day. From the graph only, no model.
async function openPerson(name) {
  let found;
  try { found = await call(`/api/person?name=${encodeURIComponent(name)}`); } catch (error) {
    $('links').replaceChildren(el('p', '', error.message));
    return;
  }
  person = name;
  known = names(found.graph);
  const {summary} = found, dayName = d => new Date(`${d}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric'});
  $('graphTitle').textContent = `Everything about ${titled(summary.name)}`;
  $('graphNote').hidden = true;
  const parts = [`${summary.plans} linked plan${summary.plans === 1 ? '' : 's'}`];
  if (summary.first) parts.push(summary.first === summary.last ? `Mentioned: ${dayName(summary.first)}` : `First mentioned: ${dayName(summary.first)}. Last mentioned: ${dayName(summary.last)}`);
  if (summary.domains.length) parts.push(summary.domains.map(title).join(', '));
  $('personSummary').textContent = parts.join(' · ');
  $('personSummary').hidden = false;
  // From the last prep on the page, so it costs nothing.
  const waiting = (lastPrep ? lastPrep.commitments : []).filter(c => c.waiting.trim().toLowerCase() === summary.name.trim().toLowerCase());
  $('waiting').replaceChildren(...waiting.map(c => el('li', '', `Waiting on you: ${c.what}${c.start ? ` (${when(c)})` : ''}`)));
  $('waiting').hidden = !waiting.length;
  $('back').textContent = `Back to ${shown.name}`;
  $('back').hidden = false;
  render(found.graph, new Set());
  $('graphBox').scrollIntoView({block: 'nearest'});
}

function render(graph, red) {
  const place = {}, boxes = {};
  known = names(graph);
  const across = !!person;  // times from many days
  const timeText = label => across ? `${new Date(`${label.slice(0, 10)}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric'})}, ${timeName(label)}` : timeName(label);
  const near = n => {  // how far down the things it is linked to are
    const at = graph.edges.filter(e => e.source === n.id || e.target === n.id)
      .map(e => place[e.source === n.id ? e.target : e.source]).filter(p => p !== undefined);
    return at.length ? at.reduce((a, b) => a + b) / at.length : 99;
  };
  const columns = ['time', 'plan', 'detail'].map(name => {
    const nodes = graph.nodes.filter(n => n.column === name);
    const rank = new Map(nodes.map(n => [n, name === 'time' ? (across ? n.label : n.label.slice(11) || '99') : near(n)]));
    nodes.sort((a, b) => rank.get(a) < rank.get(b) ? -1 : rank.get(a) > rank.get(b) ? 1 : 0);
    nodes.forEach((n, i) => place[n.id] = i / nodes.length);
    const column = el('div', 'column');
    column.append(...nodes.map(n => {
      const box = boxes[n.id] = el('button', `node ${name === 'time' ? '' : color(n.domains.find(d => domains.includes(d)))}`, name === 'time' ? timeText(n.label) : titled(n.label));
      box.type = 'button';
      box.setAttribute('aria-pressed', false);
      box.classList.toggle('clashing', [...red].some(e => [e.source, e.target].includes(n.id)));
      box.onclick = () => { chosen = chosen === n.id ? '' : n.id; mark(); };
      return box;
    }));
    return column;
  });
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('aria-hidden', 'true');
  const lines = graph.edges.map(e => {
    const line = document.createElementNS(SVG, 'path');
    line.classList.toggle('clashing', red.has(e));
    line.classList.toggle('ours', !!e.ours);
    return line;
  });
  svg.append(...[...lines].sort((a, b) => a.classList.contains('clashing') - b.classList.contains('clashing')));
  $('graph').replaceChildren(svg, ...columns);
  $('graphBox').hidden = !across && !graph.edges.length;
  $('oursNote').hidden = !graph.edges.some(e => e.ours);
  chosen = '';
  drawn = {graph, boxes, lines};
  mark();
  connect();
}

// Draws the links between the boxes where they are now.
function connect() {
  if (!drawn || $('graphBox').hidden) return;
  const all = $('graph').getBoundingClientRect();
  drawn.graph.edges.forEach((e, i) => {
    let [a, b] = [e.source, e.target].map(id => drawn.boxes[id].getBoundingClientRect());
    if (a.left > b.left) [a, b] = [b, a];
    const y1 = a.top + a.height / 2 - all.top, y2 = b.top + b.height / 2 - all.top, x1 = a.right - all.left;
    // Two in the same column are joined by a bow on their right.
    const same = a.left === b.left, x2 = (same ? b.right : b.left) - all.left, bend = same ? x1 + 22 : (x1 + x2) / 2;
    drawn.lines[i].setAttribute('d', `M${x1} ${y1}C${bend} ${y1} ${bend} ${y2} ${x2} ${y2}`);
  });
}

// Brings out the chosen box with its links, and says them in words.
function mark() {
  const {graph, boxes, lines} = drawn;
  const name = id => boxes[id].textContent;
  const mine = graph.edges.filter(e => e.source === chosen || e.target === chosen);
  const near = new Set([chosen, ...mine.flatMap(e => [e.source, e.target])]);
  $('graph').classList.toggle('choosing', !!chosen);
  for (const id in boxes) {
    boxes[id].classList.toggle('near', near.has(id));
    boxes[id].setAttribute('aria-pressed', id === chosen);
  }
  graph.edges.forEach((e, i) => lines[i].classList.toggle('near', mine.includes(e)));
  $('links').replaceChildren(...mine.map(e => {
    const line = el('p');
    line.append(el('b', '', name(e.source)), ` ${e.label} `, el('b', '', name(e.target)));
    return line;
  }));
  // A person or place in the day view: offer everything about them, across all days.
  const node = graph.nodes.find(n => n.id === chosen);
  if (!person && node && node.column === 'detail') {
    const open = el('button', '', `Everything about ${titled(node.label)}`);
    open.type = 'button';
    open.onclick = () => openPerson(node.label);
    $('links').append(open);
  }
}

// What is stored about one commitment, shown with the card it belongs to.
function source(c) {
  const box = el('div', color(c.domain));
  box.append(el('h3', '', c.what), el('p', 'note', 'From your memory'), ...c.passages.map(stored));
  return box;
}

// One stored passage. Under a day it leaves out that day's date, which is on the page already.
// The line below keeps its date: that is when it was said.
function stored(p, day) {
  const item = el('div', p.domain === 'correction' ? 'passage correction' : 'passage ' + color(p.domain));
  item.append(el('p', '', day ? glance(p.text, day, false) : p.text), el('small', '', `${p.title} (${p.source})`));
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
    ...prep.busy.map(({task, event}) => el('li', '', `Heads-up: “${commitments[task].what}” is due at ${clock(commitments[task].start)}, and you'll be at “${commitments[event].what}” then. Do it before.`)),
    ...prep.tight.map(({first, second, minutes}) => el('li', '', `${minutes ? `Only ${minutes} minutes` : 'No time at all'} between “${commitments[first].what}” and “${commitments[second].what}”. I don't know how long the way takes.`)),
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
  let clash = 0;
  const ready = await work($('prepStatus'), `Recalling ${day.name} from memory. This takes about 10 seconds.`, async () => {
    const found = await call('/api/prep', {day: day.date});
    show(found);
    clash = found.clashes.length;
    drawGraph(found);
    if (clash) clashDays.set(day.date, clash); else clashDays.delete(day.date);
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

// Forgets one thing the user said. It can't be undone, so it takes a second click.
function forgetButton(c) {
  const button = el('button', 'forget', 'Forget');
  button.type = 'button';
  button.disabled = working;
  button.setAttribute('aria-label', `Forget “${c.text}”`);
  button.onblur = () => { button.textContent = 'Forget'; };
  button.onclick = async () => {
    if (button.textContent === 'Forget') { button.textContent = 'Really forget?'; return; }
    await work($('correctStatus'), 'Forgetting it.', async () => {
      await call('/api/forget', {item: c.item});
      clashDays.clear();
      await showStart();
      choose(shown.date);  // what was recalled may have used it
      return 'Forgotten';
    });
  };
  return button;
}

// What the user told, newest first: the latest three, or all of them.
let allTold = false, fresh = '';
function drawTold() {
  const when = c => (c.title.match(/\d{4}-\d\d-\d\d( \d\d:\d\d)?/) || [''])[0];
  // Newest first, and one just added before anything saved in the same minute.
  const told = [...saved].sort((a, b) => when(b).localeCompare(when(a)) || (b.text === fresh) - (a.text === fresh));
  $('toldTitle').textContent = `What you told Kip · ${told.length}`;
  $('corrections').replaceChildren(...told.slice(0, allTold ? told.length : 3).map(c => {
    const item = el('li'), said = el('span', 'said', c.text), stamp = when(c);
    said.tabIndex = 0;
    said.title = c.text;
    said.onclick = () => said.classList.toggle('open');
    item.append(said);
    // A correction says so in its words; Cognee does not store it apart from something new.
    if (/^correction\b/i.test(c.text)) item.append(el('span', 'tag', 'Correction'));
    if (stamp) {
      const time = el('time', '', shortTime(stamp));
      time.dateTime = stamp.replace(' ', 'T');
      item.append(time);
    }
    if (c.item) item.append(forgetButton(c));
    if (fresh && c.text === fresh) {
      item.classList.add('fresh');
      setTimeout(() => item.classList.remove('fresh'), 600);  // then the tint fades, see style.css
    }
    return item;
  }));
  fresh = '';
  $('moreTold').hidden = told.length <= 3;
  $('moreTold').textContent = allTold ? 'Show fewer' : `Show all (${told.length})`;
  $('moreTold').setAttribute('aria-expanded', allTold);
  $('told').hidden = !told.length;
}

// "Tue 3:12 PM" in the last week, "Dec 8" before it.
function shortTime(stamp) {
  const day = new Date(`${stamp.slice(0, 10)}T12:00Z`);
  if (stamp.slice(0, 10) <= later(today, -7)) return day.toLocaleDateString('en-US', {timeZone: 'UTC', month: 'short', day: 'numeric'});
  const weekday = day.toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'short'});
  return stamp.length > 10 ? `${weekday} ${clock(stamp.slice(11))}` : weekday;
}

// The people and places (the detail column) in a graph, as Cognee wrote them.
function names(graph) {
  return new Set(graph.nodes.filter(n => n.column === 'detail').map(n => n.label.trim().toLowerCase()));
}

// Names as they are written in Cognee's graph, lower case, shown with capitals. You stays You.
// Small words stay small after the first, and so does a word after a hyphen: "Check-in with Dana".
// Cognee drops apostrophes, so "nanas" is shown as "Nana's", but only when Nana is in the graph.
const SMALL = new Set(['with', 'and', 'or', 'for', 'of', 'to', 'in', 'on', 'at', 'the', 'a', 'an', 'by']);
function titled(name) {
  if (name === 'You') return name;
  let first = true;
  return name.split(/(\s+|-)/).map((word, i, parts) => {
    if (!/\p{L}/u.test(word)) return word;
    const lower = word.toLowerCase();
    if (lower.length > 3 && lower.endsWith('s') && !known.has(lower) && known.has(lower.slice(0, -1))) {
      word = `${word.slice(0, -1)}'s`;
    }
    const keep = !first && (SMALL.has(lower) || parts[i - 1] === '-');
    first = false;
    return keep ? (SMALL.has(lower) ? lower : word) : word.charAt(0).toUpperCase() + word.slice(1);
  }).join('');
}

async function showStart() {
  const start = await call('/api/start');
  saved = start.corrections;
  domains = start.domains;
  ({today, dated, weekly} = start);
  $('text').maxLength = start.limit;
  drawTold();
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

// Below the month: the day pointed at or chosen, how much memory holds, and a glance at three notes.
function peek(date) {
  const name = new Date(`${date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric'});
  const found = notes(date), count = found.length, clashes = clashDays.get(date);
  const head = el('p', 'head');
  head.append(el('b', '', name), ` · ${count ? `${count} note${count > 1 ? 's' : ''}` : 'Nothing in memory'}`,
    ...(clashes ? [el('span', 'clash', ` · ${clashes} clash${clashes > 1 ? 'es' : ''}`)] : []));
  $('peek').replaceChildren(head, ...found.slice(0, 3).map(p => {
    const line = el('p', 'glance', glance(p.text, date));
    line.title = p.text;
    return line;
  }), ...(count > 3 ? [el('p', 'more', `+ ${count - 3} more`)] : []));
}

// A note under the calendar, without the day the calendar already shows: "7:10 AM · My train gets in".
// Display only. It removes 2026-12-17 and "on/this/next Thursday" for that day, and leads with a time.
function glance(text, date, lead = true) {
  const weekday = new Date(`${date}T12:00Z`).toLocaleDateString('en-US', {timeZone: 'UTC', weekday: 'long'});
  let words = text
    .replace(new RegExp(`(?:\\bon\\s+)?${date},?`, 'g'), ' ')
    // Singular only: "on Thursdays" says it repeats, which the calendar does not show.
    .replace(new RegExp(`\\b(?:(?:on|this|next|coming)\\s+)?${weekday}\\b(?!s),?`, 'gi'), ' ');
  let time = '';
  const clockAt = /(?:\b(?:at|from)\s+)?\b(\d{1,2})(?::([0-5]\d))?\s*([ap])\.?m\b|(?:\b(?:at|from)\s+)?\b([01]?\d|2[0-3]):([0-5]\d)\b|(?:\bat\s+)?\bnoon\b/i;
  const found = lead && words.match(clockAt);  // without lead, the time stays where it is
  if (found) {
    let hour, minute;
    if (found[1]) [hour, minute] = [+found[1] % 12 + (found[3].toLowerCase() === 'p' ? 12 : 0), +(found[2] || 0)];
    else if (found[4]) [hour, minute] = [+found[4], +found[5]];
    else [hour, minute] = [12, 0];
    if (hour < 24) {
      time = `${hour % 12 || 12}:${String(minute).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`;
      // "moved to 4pm" needs its time to make sense, so it stays there too.
      const kept = !/^(?:at|from)\s/i.test(found[0]) && /\b(?:to|until|till|by)\s*$/i.test(words.slice(0, found.index));
      if (!kept) words = words.replace(found[0], ' ');
    }
  }
  for (let before = ''; before !== words;) {
    before = words;
    words = words
      .replace(/\(\s*[,;]?\s*\)/g, ' ')            // "( )" left by a date in brackets
      .replace(/\s+([,.;:!?)])/g, '$1')            // no space before punctuation
      .replace(/([,;:])(?=\s*[,.;:!?)]|\s*$)/g, '') // a comma with nothing after it
      .replace(/\s{2,}/g, ' ')
      .replace(/\bby at\b/gi, 'by')                  // "by Thursday at 5pm" becomes "by 5pm"
      .replace(/\b(?:on|this) (?=at\b)/gi, '')
      .trim()
      .replace(/^[,;:·\-–]+\s*/, '')
      .replace(/\s+\b(?:on|at|by|this|for|from|until)$/i, '');
  }
  words = words.charAt(0).toUpperCase() + words.slice(1);
  return time ? (words ? `${time} · ${words}` : time) : words;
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
  $('notes').replaceChildren(...found.map(p => stored(p, shown.date)));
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
  $('notesTitle').textContent = `What Kip knows about ${shown.name}`;
  $('dateText').textContent = say({month: 'short', day: 'numeric', year: 'numeric'}) + near;
  $('dateLine').textContent = $('dateText').textContent;
  $('prep').textContent = `Prep me for ${shown.name}`;
  $('result').hidden = true;
  status($('prepStatus'), '', '');
  refresh();
  drawGraph();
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
    fresh = answer.remembered;  // shown with a tint at the top of the list, so the user sees it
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
  // The icon and words say what a click gives.
  const next = name === 'light' ? 'dark' : 'light';
  $('theme').textContent = next === 'dark' ? '☾' : '☀';
  $('theme').setAttribute('aria-label', `Switch to ${next} mode`);
  $('theme').title = `Switch to ${next} mode`;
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
new ResizeObserver(connect).observe($('graph'));
showStart().catch(error => status($('prepStatus'), 'error', error.message));
$('back').onclick = () => drawGraph(lastPrep);
$('moreTold').onclick = () => { allTold = !allTold; drawTold(); };
