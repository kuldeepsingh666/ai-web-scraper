import { toCsv } from './csv.js';

const $ = (id) => document.getElementById(id);
const number = (value) => value.toLocaleString('en-IN');
const plural = (count, word) => `${number(count)} ${word}${count === 1 ? '' : 's'}`;

const element = (tag, text = '', className = '') => {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
};

const EXAMPLE = {
  url: 'https://books.toscrape.com',
  description: "the title, the price and whether it's in stock",
};

let page = null; // the open page
let table = null; // { columns, rows, skipped }
let reading = null; // stops the model
let columnsAreOurs = true; // the model chose what's in the columns box
let follow = true; // the page's text moves along with the model

// Values are marked in the page's text without changing it, in their column's color.
// Browsers without this feature only scroll to them.
const COLORS = 6;
const colorOf = (column) => column % COLORS;
function markers(name, priority) {
  return Array.from({ length: COLORS }, (_, color) => {
    if (!('highlights' in CSS)) return new Set();
    const marker = new Highlight();
    marker.priority = priority;
    CSS.highlights.set(`${name}-${color}`, marker);
    return marker;
  });
}
const found = markers('found', 0);
const chosen = markers('chosen', 1);
const wipe = (markerList) => { for (const marker of markerList) marker.clear(); };

function say(id, message, isError = false) {
  $(id).textContent = message;
  $(id).classList.toggle('error', isError);
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: { 'Content-Type': 'application/json' },
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error("The app isn't answering. Check that python main.py is still running.");
  }
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(typeof detail === 'string' ? detail : `Something went wrong (${response.status}). Try again.`);
  }
  return response;
}

/* Models */

async function loadModels() {
  let answer;
  try {
    answer = await (await request('api/models')).json();
  } catch (error) {
    answer = { models: [], problem: error.message };
  }
  const before = $('model').value;
  $('model').replaceChildren(...answer.models.map((name) => new Option(name)));
  if (answer.models.includes(before)) $('model').value = before;
  $('problem').hidden = !answer.problem;
  $('problem').firstElementChild.textContent = answer.problem ?? '';
  for (const part of document.querySelectorAll('.model')) part.hidden = !answer.models.length;
}

/* The page */

export async function openPage(url, description = '') {
  stop();
  const busy = (state) => { for (const button of $('open').querySelectorAll('button')) button.disabled = state; };
  busy(true);
  say('open-status', 'Opening the page in Chrome. This takes a few seconds.');
  try {
    const response = await request('api/pages', { method: 'POST', body: JSON.stringify({ url }) });
    page = await response.json();
    say('open-status', '');
    showPage(description);
  } catch (error) {
    say('open-status', error.message, true);
  } finally {
    busy(false);
  }
}

function showPage(description) {
  clearTable();
  say('status', '');
  $('url').value = page.url;
  $('page-title').textContent = page.title;
  $('page-link').href = page.url;
  $('page-link').textContent = new URL(page.url).host;
  const length = page.pieces.reduce((sum, piece) => sum + piece.length, 0);
  const parts = page.pieces.length;
  $('page-size').textContent = plural(length, 'character') + (parts > 1 ? `, read in ${parts} parts` : '');
  $('text').replaceChildren(...page.pieces.map((piece) => element('p', piece)));
  $('text').scrollTop = 0;
  $('description').value = description;
  $('columns').value = '';
  columnsAreOurs = true;
  $('start').hidden = true;
  $('ask').hidden = false;
  show('table');
  $('description').focus({ preventScroll: true });
}

// Safari doesn't draw marks that were added while the page was hidden, so add them again.
function redraw() {
  for (const marker of [...found, ...chosen]) {
    const ranges = [...marker];
    marker.clear();
    for (const range of ranges) marker.add(range);
  }
}

// Small screens show either the table or the page.
function show(view) {
  document.body.dataset.view = view;
  $('show-table').setAttribute('aria-pressed', view === 'table');
  $('show-page').setAttribute('aria-pressed', view === 'page');
  if (view === 'table') $('table').querySelector('.picked')?.scrollIntoView({ block: 'center' });
  if (view === 'page') redraw();
}

function rangeOf(piece, [start, end]) {
  const range = document.createRange();
  const text = $('text').children[piece].firstChild;
  range.setStart(text, start);
  range.setEnd(text, end);
  return range;
}

function scrollTo(range) {
  const pane = $('text');
  const place = range.getBoundingClientRect();
  const box = pane.getBoundingClientRect();
  pane.scrollTop += place.top - box.top - box.height / 3;
}

/* The table */

function clearTable() {
  table = null;
  wipe(found);
  wipe(chosen);
  $('table').hidden = $('download').hidden = true;
  $('count').textContent = '';
  $('table').tHead.replaceChildren();
  $('table').tBodies[0].replaceChildren();
}

function startTable(columns) {
  table = { columns, rows: [], skipped: [] };
  const letters = element('tr', '', 'letters');
  letters.setAttribute('aria-hidden', 'true');
  letters.append(element('td'), ...columns.map((_, index) => element('td', String.fromCharCode(65 + index))));
  const names = element('tr');
  names.append(element('td'), ...columns.map((name, index) => {
    const heading = element('th', name, `c${colorOf(index)}`);
    heading.scope = 'col';
    return heading;
  }));
  $('table').tHead.replaceChildren(letters, names);
  $('table').hidden = false;
  if (columnsAreOurs) $('columns').value = columns.join(', ');
}

function addRow({ piece, cells }) {
  const places = cells.flatMap(({ at }, column) => (at ? [{ range: rangeOf(piece, at), color: colorOf(column) }] : []));
  const row = element('tr');
  const index = table.rows.push({ cells, places });

  const first = element('td');
  const button = element('button', index, 'number');
  button.type = 'button';
  button.setAttribute('aria-label', `Show row ${index} on the page`);
  button.setAttribute('aria-pressed', 'false');
  button.disabled = !places.length;
  first.append(button);
  row.append(first);

  for (const { value, at } of cells) {
    const cell = element('td');
    if (value && !at) {
      cell.className = 'unsure';
      cell.append(element('span', value), element('span', ' (not on the page)', 'hidden'));
    } else {
      cell.textContent = value;
    }
    row.append(cell);
  }
  $('table').tBodies[0].append(row);
  $('count').textContent = plural(index, 'row');
  $('download').hidden = false;

  for (const { range, color } of places) found[color].add(range);
  if (follow && places.length) scrollTo(places[0].range);
}

function choose(row) {
  const { places } = table.rows[row.sectionRowIndex];
  if (!places.length) return;
  for (const other of $('table').querySelectorAll('.picked')) {
    other.classList.remove('picked');
    other.querySelector('button').setAttribute('aria-pressed', 'false');
  }
  row.classList.add('picked');
  row.querySelector('button').setAttribute('aria-pressed', 'true');
  wipe(chosen);
  for (const { range, color } of places) chosen[color].add(range);
  follow = false;
  show('page');
  scrollTo(places[0].range);
}

/* Reading */

function showReading(piece) {
  for (const [index, node] of [...$('text').children].entries()) node.classList.toggle('reading', index === piece);
}

function summary() {
  const { rows, skipped } = table;
  const unsure = rows.flatMap((row) => row.cells).filter((cell) => cell.value && !cell.at).length;
  const notes = [];
  if (!rows.length && !skipped.length) notes.push("Nothing on the page matched. Try the words that the page itself uses.");
  if (rows.length) notes.push('Choose a row to see it on the page.');
  if (unsure) {
    notes.push(unsure === 1
      ? "One value isn't on the page word for word, so check it. It has a red corner."
      : `${number(unsure)} values aren't on the page word for word, so check them. They have a red corner.`);
  }
  if (skipped.length) {
    notes.push(`The model couldn't read ${plural(skipped.length, 'part')} of the page, so some rows may be missing.`);
  }
  return notes.join(' ');
}

function handle(event) {
  if (event.type === 'columns') startTable(event.columns);
  if (event.type === 'row') addRow(event);
  if (event.type === 'skipped') table.skipped.push(event.piece);
  if (event.type === 'error') throw new Error(event.message);
  if (event.type === 'reading') {
    showReading(event.piece);
    const parts = page.pieces.length;
    say('status', parts > 1 ? `Reading part ${event.piece + 1} of ${parts}.` : 'Reading the page.');
  }
  return event.type === 'done';
}

async function makeTable() {
  clearTable();
  show('table');
  follow = true;
  const controller = reading = new AbortController();
  const columns = $('columns').value.split(/[,\n]/).map((name) => name.trim()).filter(Boolean);
  $('go').textContent = 'Stop';
  say('status', columns.length ? 'Starting the model.' : 'The model is choosing the columns.');
  try {
    const response = await request(`api/pages/${page.id}/table`, {
      method: 'POST',
      signal: controller.signal,
      body: JSON.stringify({
        description: $('description').value.trim(),
        columns,
        ...($('model').value && { model: $('model').value }),
      }),
    });
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = '';
    let done = false;
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      const lines = (rest + part.value).split('\n');
      rest = lines.pop();
      for (const line of lines) done = handle(JSON.parse(line)) || done;
    }
    if (!done) throw new Error('The answer stopped early. Try again.');
    say('status', summary());
    $('table').hidden = !table.rows.length;
  } catch (error) {
    if (reading !== controller) return; // another page or table has taken over
    if (error.name === 'AbortError') say('status', `Stopped. ${table?.rows.length ? summary() : ''}`);
    else say('status', error.message, true);
    if (table && !table.rows.length) $('table').hidden = true;
  } finally {
    if (reading === controller) {
      reading = null;
      $('go').textContent = 'Make table';
      showReading(-1);
    }
  }
}

function stop() {
  reading?.abort();
}

function download() {
  const rows = [table.columns, ...table.rows.map((row) => row.cells.map((cell) => cell.value))];
  const link = element('a');
  link.href = URL.createObjectURL(new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8' }));
  link.download = `${page.title.replace(/[\\/:*?"<>|\s]+/g, ' ').trim().slice(0, 80) || 'table'}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/* Events */

$('open').addEventListener('submit', (event) => {
  event.preventDefault();
  openPage($('url').value.trim());
});
$('example')?.addEventListener('click', () => {
  $('url').value = EXAMPLE.url;
  openPage(EXAMPLE.url, EXAMPLE.description);
});
$('ask').addEventListener('submit', (event) => {
  event.preventDefault();
  if (reading) stop();
  else if ($('description').value.trim()) makeTable();
});
$('description').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!reading) $('ask').requestSubmit();
  }
});
$('description').addEventListener('input', () => {
  if (columnsAreOurs) $('columns').value = ''; // they belong to the description before
});
$('columns').addEventListener('input', () => { columnsAreOurs = !$('columns').value.trim(); });
$('table').addEventListener('click', (event) => {
  const row = event.target.closest('tbody tr');
  if (row && getSelection().isCollapsed) choose(row);
});
for (const type of ['wheel', 'touchmove', 'pointerdown', 'keydown']) {
  $('text').addEventListener(type, () => { follow = false; }, { passive: true });
}
$('download').addEventListener('click', download);
$('show-table').addEventListener('click', () => show('table'));
$('show-page').addEventListener('click', () => show('page'));
$('check').addEventListener('click', loadModels);
loadModels();
