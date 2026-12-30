const $ = id => document.getElementById(id);
const bn = n => String(n).replace(/\d/g, d => '০১২৩৪৫৬৭৮৯'[d]);
let books = [], job = null, page = 1, lines = [], current = null, timer = null, batch = null, state = {};
const pending = new Map();

async function api(path, body) {
  const options = body === undefined ? {} : {method: 'POST', body: JSON.stringify(body)};
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || 'কিছু একটা ভুল হয়েছে');
  return data;
}
const fail = error => alert(error instanceof TypeError ? 'অ্যাপ বন্ধ আছে। Start.command আবার চালান।' : error.message);

// ---------- shelf and progress ----------
function setStatus(text, kind) {
  $('status').textContent = text;
  $('status').className = text ? 'chip ' + kind : '';
  $('status').title = text;
}
async function refresh() {
  let data;
  try { data = await api('/api/books'); }
  catch { setStatus('অ্যাপের সাথে যোগাযোগ নেই। Start.command চালান।', 'bad'); return; }
  books = data.books;
  state = data.worker;
  $('version').textContent = 'ভার্সন ' + bn(data.version);
  $('warning').hidden = !data.api_key_warning;
  const reading = books.find(b => b.id === state.job);
  $('pause').hidden = !state.running;
  $('pause').disabled = state.pausing;
  if (state.running) {
    setStatus(state.pausing ? 'এই পাতা শেষ করে থামবে…'
      : state.page ? `পাতা ${bn(state.page)} পড়া হচ্ছে (${bn(state.seconds || 0)} সেকেন্ড) · ${bn(reading.done_count)}/${bn(reading.wanted_count)} শেষ` : 'শুরু হচ্ছে…', 'good');
  } else setStatus(state.error ? 'পড়া আটকে গেছে: ' + state.error : '', 'bad');
  if (!$('shelf').hidden) drawShelf();
  if (!$('review').hidden && !lines.length && books.find(b => b.id === job)?.read.includes(page)) loadPage(page);
  showExport(data.exports[job]);
  showNotice(data.notice);
}

// the same news the Mac notification carries, kept on screen until he closes it
let notice = null, toastTimer = null;
function showNotice(news) {
  if (news?.at !== notice?.at) {
    clearTimeout(toastTimer);
    if (news) toastTimer = setTimeout(dismiss, 15000);  // the Mac keeps its own copy
  }
  notice = news;
  $('toast').hidden = !news || localStorage.getItem('seen') === String(news.at);
  if ($('toast').hidden) return;
  $('toastTitle').textContent = news.title;
  $('toastText').textContent = news.text;
}
function dismiss() {
  if (!notice) return;
  localStorage.setItem('seen', String(notice.at));
  $('toast').hidden = true;
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function icon(d) {
  const picture = svg('svg', {viewBox: '0 0 24 24', width: 15, height: 15, fill: 'none', stroke: 'currentColor',
    'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true'});
  picture.append(svg('path', {d}));
  return picture;
}

function drawShelf() {
  const list = $('books');
  if (list.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  const readPages = books.reduce((n, b) => n + b.read.length, 0);
  $('shelf').classList.toggle('has', books.length > 0);
  $('summary').textContent = books.length ? `${bn(books.length)} টি বই · ${bn(readPages)} পাতা পড়া হয়েছে` : 'PDF দিন, সম্পাদনা করা যায় এমন Word নিন।';
  $('sideBooks').replaceChildren(...books.map(book => {
    const item = el('button', {className: 'nav', title: book.name, disabled: !book.read.length, onclick: () => openBook(book.id)},
      el('i', {className: 'dot ' + bookState(book)[0]}), el('span', {textContent: book.name}));
    return el('li', {}, item);
  }));
  list.replaceChildren(...books.map(book => {
    const range = el('input', {value: book.wanted || `1-${book.pages}`, size: 14});
    const mine = state.running && state.job === book.id;
    const start = el('button', {textContent: book.done_count ? 'বাকিটা পড়ুন' : 'পড়া শুরু', className: 'strong', disabled: state.running});
    start.onclick = () => api(`/api/books/${book.id}/read`, {pages: range.value}).then(refresh, fail);
    const open = el('button', {textContent: 'দেখুন ও ঠিক করুন', disabled: !book.read.length});
    open.onclick = () => openBook(book.id);
    const lost = book.edits ? `\nআপনার হাতে ঠিক করা ${bn(book.edits)} টি লাইন হারিয়ে যাবে, আর ফেরানো যাবে না।` : '';
    const again = el('button', {title: 'শুরু থেকে আবার পড়া', disabled: state.running && !mine, className: 'quiet'});
    again.onclick = () => {
      if (!confirm(`“${book.name}” শুরু থেকে আবার পড়া হবে। এখন পর্যন্ত পড়া লেখা মুছে যাবে।${lost}\nচালাবেন?`)) return;
      api(`/api/books/${book.id}/restart`, {}).then(refresh, fail);
    };
    const remove = el('button', {title: 'এই বইয়ের সব ডেটা মুছে ফেলা', className: 'quiet danger'});
    remove.onclick = () => {
      if (!confirm(`“${book.name}” বইয়ের সব ডেটা এই Mac থেকে মুছে যাবে: পড়া লেখা, পাতার ছবি, অ্যাপে বানানো Word।${lost}\n` +
                   'দরকারি Word ফাইল আগে নামিয়ে রাখুন। আপনার আসল PDF মুছবে না।\nমুছে ফেলবেন?')) return;
      api(`/api/books/${book.id}/delete`, {}).then(refresh, fail);
    };
    again.append(icon('M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5'), 'রিস্টার্ট');
    remove.append(icon('M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5'), 'ক্যাশ ক্লিয়ার');
    const minutes = Math.ceil((book.wanted_count - book.done_count) * 1.5);
    const [kind, label] = bookState(book);
    return el('li', {},
      el('div', {className: 'top'},
        el('div', {className: 'badge', textContent: [...book.name][0], ariaHidden: 'true'}),
        el('div', {},
          el('strong', {className: 'name', textContent: book.name, title: book.name}),
          el('div', {className: 'meta'}, el('span', {className: 'state ' + kind, textContent: label}),
            ` · মোট ${bn(book.pages)} পাতা · পড়া হয়েছে ${bn(book.read.length)}` + (mine ? ` · বাকি আনুমানিক ${bn(minutes)} মিনিট` : '')))),
      el('progress', {className: kind, max: book.wanted_count, value: book.done_count}),
      el('div', {className: 'row'}, el('label', {className: 'range'}, 'কোন পাতা', range), el('span', {className: 'gap'}), open, start),
      el('div', {className: 'row foot'}, again, remove));
  }));
}

function bookState(book) {
  if (state.running && state.job === book.id) return ['running', 'পড়া চলছে'];
  if (state.error && state.job === book.id) return ['stopped', 'আটকে গেছে'];
  if (book.done_count >= book.wanted_count && book.done_count) return ['done', 'পড়া শেষ'];
  return book.done_count ? ['stopped', 'থেমে আছে'] : ['', 'পড়া শুরু হয়নি'];
}

async function upload(file) {
  if (!file) return;
  setStatus('ফাইল নেওয়া হচ্ছে…', 'good');
  try {
    const response = await fetch('/api/books?name=' + encodeURIComponent(file.name), {method: 'POST', body: file});
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail);
  } catch (e) { fail(e); }
  refresh();
}

// ---------- review ----------
function openBook(id) {
  if (notice?.job === id) dismiss();
  job = id;
  const book = books.find(b => b.id === id);
  $('title').textContent = book.name;
  $('page').max = book.pages;
  $('shelf').hidden = true;
  $('review').hidden = false;
  document.body.className = 'work';
  loadPage(book.read[0] || 1);
  countDoubts();
}

async function home() {
  await flush();
  job = null;
  $('title').textContent = 'আমার বই';
  $('review').hidden = true;
  $('shelf').hidden = false;
  document.body.className = 'home';
  refresh();
}

async function loadPage(number, focus) {
  await flush();
  const book = books.find(b => b.id === job);
  page = Math.min(Math.max(1, number || 1), book.pages);
  $('page').value = page;
  const data = await api(`/api/books/${job}/page/${page}`).catch(fail);
  if (!data) return;
  lines = data.lines;
  current = null;
  idle();
  $('flags').replaceChildren();
  $('sheet').hidden = !data.read;
  if (data.read) { $('image').onload = () => { fit(); overview(); }; $('image').src = `/api/image/${job}/${page}`; }
  drawPage(data);
  overview();
  $('lines').scrollTop = 0;
  if (focus !== undefined) $('lines').querySelector(`[data-idx="${focus}"] .edit`)?.focus();
}

// ---------- the page, laid out like the book ----------
let sheetWidth = 0;
function drawPage(data) {
  const holder = $('lines');
  if (!data.read || (!lines.length && !data.layout?.some(b => b.type === 'figure'))) {
    holder.replaceChildren(el('p', {id: 'empty', textContent: data.read ? 'এই পাতায় কোনো লেখা পাওয়া যায়নি।' : 'এই পাতা এখনো পড়া হয়নি।'}));
    return;
  }
  const byIdx = new Map(lines.map(l => [l.idx, l]));
  const [width, height] = data.size || [420, 620];
  const bounds = data.bounds || [30, 30, width - 30, height - 30];
  sheetWidth = width;
  const sheet = el('div', {className: 'paper'});
  Object.assign(sheet.style, {width: width + 'px', minHeight: height + 'px',
    padding: `${bounds[1]}px ${Math.max(8, width - bounds[2])}px 12px ${bounds[0]}px`});
  const draw = (ids, parent) => ids.forEach(i => parent.append(drawLine(byIdx.get(i))));
  const layout = data.layout || lines.map(l => ({type: 'para', lines: [l.idx]}));
  layout.forEach((block, n) => {
    let node;
    if (block.type === 'figure') {
      const [x0, , x1] = block.box;
      node = el('img', {className: 'figure', src: `/api/figure/${job}/${page}/${n}`, alt: 'ছবি'});
      node.style.width = (x1 - x0) * 0.24 + 'px';
    } else if (block.type === 'diagram') {
      node = drawDiagram(block, byIdx);
    } else if (block.type === 'table') {
      const group = el('colgroup', {}, ...block.widths.map(w => { const c = el('col'); c.style.width = w + 'px'; return c; }));
      node = el('table', {dir: block.rtl ? 'rtl' : 'ltr', className: block.ruled ? 'ruled' : ''}, group);
      node.style.width = block.widths.reduce((a, b) => a + b, 0) + 'px';
      for (const row of block.rows) {
        const tr = el('tr');
        let at = 0;
        for (const cell of [...row].sort((a, b) => a.col - b.col)) {
          while (at < cell.col) { tr.append(el('td')); at++; }
          const td = el('td', {colSpan: cell.span});
          if (cell.shade) td.style.background = '#' + cell.shade;
          draw(cell.lines, td);
          tr.append(td);
          at += cell.span;
        }
        node.append(tr);
      }
    } else {
      node = el('div', {className: block.type === 'note' ? 'note' : 'para'});
      if (block.shade) node.style.background = '#' + block.shade;
      if (block.align === 'center' || block.align === 'right') node.style.textAlign = block.align;
      if (block.heading) node.classList.add('heading');
      draw(block.lines, node);
    }
    if (block.indent) node.style.marginInlineStart = block.indent + 'px';
    if (block.space) node.style.marginTop = block.space + 'px';
    sheet.append(node);
  });
  holder.replaceChildren(sheet);
  fit();
}

function svg(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

// a rebuilt diagram: its shapes drawn, and every label an editable line at its place
function drawDiagram(block, byIdx) {
  const [x0, y0, x1, y1] = block.box, width = x1 - x0, height = y1 - y0;
  const picture = svg('svg', {viewBox: `0 0 ${width} ${height}`});
  for (const s of block.shapes) {
    if (s.kind === 'path') {
      const d = s.paths.map(p => 'M' + p.map(q => q.join(' ')).join('L') + 'Z').join('');
      picture.append(svg('path', {d, fill: '#' + s.fill, 'fill-rule': 'evenodd'}));
      continue;
    }
    const [a, b, c, d] = s.box, weight = s.line ? s.weight : 0;
    const look = {fill: '#' + s.fill, stroke: s.line ? '#' + s.line : 'none', 'stroke-width': weight};
    picture.append(s.kind === 'rect'
      ? svg('rect', {x: a + weight / 2, y: b + weight / 2, width: c - a - weight, height: d - b - weight, rx: 14, ...look})
      : svg('ellipse', {cx: (a + c) / 2, cy: (b + d) / 2, rx: (c - a - weight) / 2, ry: (d - b - weight) / 2, ...look}));
  }
  const node = el('div', {className: 'diagram'}, picture);
  node.style.width = width * 0.24 + 'px';
  node.style.height = height * 0.24 + 'px';
  for (const i of block.lines) {
    const line = byIdx.get(i), [a, b, c, d] = line.box, row = drawLine(line);
    const left = a - x0 < 0.04 * width;
    Object.assign(row.style, {left: (left ? a - x0 : (a + c) / 2 - x0) * 0.24 + 'px',
      top: ((b + d) / 2 - y0) * 0.24 + 'px', transform: `translate(${left ? '-2px' : '-50%'}, -50%)`});
    node.append(row);
  }
  return node;
}

// both pages are shown whole, side by side; the view button switches to full width
let wide = localStorage.getItem('wide') === '1';
function fit() {
  const image = $('image'), pane = $('imagePane');
  if (image.naturalWidth) {
    const w = pane.clientWidth - 20, h = pane.clientHeight - 20;
    $('sheet').style.width = Math.max(200, wide ? w : Math.min(w, h * image.naturalWidth / image.naturalHeight)) + 'px';
  }
  const paper = $('lines').querySelector('.paper');
  if (!paper) return;
  paper.style.zoom = 1;
  const w = ($('lines').clientWidth - 20) / sheetWidth, h = ($('lines').clientHeight - 20) / paper.offsetHeight;
  paper.style.zoom = Math.max(0.4, wide ? w : Math.min(w, h));
}
const watch = new ResizeObserver(() => fit());
watch.observe($('imagePane'));
watch.observe($('lines'));

// the doubtful lines of this page: a list beside the text, and red frames on the original
function place(node, [x0, y0, x1, y1], pad) {
  const w = $('image').naturalWidth, h = $('image').naturalHeight;
  Object.assign(node.style, {left: (x0 - pad) / w * 100 + '%', top: (y0 - pad) / h * 100 + '%',
    width: (x1 - x0 + 2 * pad) / w * 100 + '%', height: (y1 - y0 + 2 * pad) / h * 100 + '%'});
}
function overview() {
  const doubtful = lines.filter(l => l.doubtful);
  $('pageDoubts').textContent = doubtful.length ? bn(doubtful.length) + ' টি' : '✓ নেই';
  $('pageDoubts').className = 'chip ' + (doubtful.length ? 'bad' : 'good');
  $('doubts').replaceChildren(...doubtful.map(line => {
    const text = el('button', {dir: line.rtl ? 'rtl' : 'ltr'});
    fill(text, line);
    text.onclick = () => $('lines').querySelector(`[data-idx="${line.idx}"] .edit`)?.focus();
    return el('li', {}, text);
  }));
  if (!$('image').naturalWidth) return;
  $('flags').replaceChildren(...doubtful.map(line => {
    const flag = el('button', {title: 'সন্দেহের লাইন', onclick: () => $('lines').querySelector(`[data-idx="${line.idx}"] .edit`)?.focus()});
    place(flag, line.box, 6);
    return flag;
  }));
}

function fill(edit, line) {
  let word = 0, inWord = false, marked = false;
  const nodes = [];
  for (const [text, style] of line.parts) {
    for (const piece of text.split(/(\s+)/)) {
      if (!piece) continue;
      if (!piece.trim()) { inWord = false; nodes.push(document.createTextNode(piece)); continue; }
      if (!inWord) { marked = line.marks[word++]; inWord = true; }
      const node = el(marked ? 'mark' : 'span', {textContent: piece});
      if (style) {
        Object.assign(node.style, {fontSize: style.size + 'px', fontWeight: style.bold ? 'bold' : '',
          fontStyle: style.italic ? 'italic' : '', color: '#' + style.color});
        if (style.mono) node.classList.add('mono');
        if (style.bold) node.classList.add('bold');
      }
      nodes.push(node);
    }
  }
  edit.replaceChildren(...nodes);
}

function drawLine(line) {
  const edit = el('div', {className: 'edit', contentEditable: 'plaintext-only', spellcheck: false, dir: line.rtl ? 'rtl' : 'ltr'});
  fill(edit, line);
  if (!line.parts[0]?.[1]) edit.style.fontSize = Math.max(9, Math.min(20, (line.box[3] - line.box[1]) * 0.15)) + 'px';
  const restore = el('button', {className: 'restore', textContent: '↺', title: 'যন্ত্রের পড়া লেখায় ফিরুন', hidden: !line.reviewed});
  const row = el('div', {className: 'line' + (line.doubtful ? ' doubtful' : '') + (line.reviewed ? ' reviewed' : '')}, edit, restore);
  row.dataset.idx = line.idx;
  edit.onfocus = () => { current = {line, edit, row}; show(line); };
  edit.oninput = () => {
    line.text = edit.textContent;
    const key = `${job}/${page}/${line.idx}`;
    clearTimeout(pending.get(key)?.timer);
    const send = () => save(line, row, {page: Number(key.split('/')[1]), idx: line.idx, text: line.text}, key);
    pending.set(key, {send, timer: setTimeout(send, 600)});
  };
  restore.onclick = async () => {
    const data = await api(`/api/books/${job}/fix`, {page, idx: line.idx, restore: true}).catch(fail);
    if (!data) return;
    Object.assign(line, data.line);
    fill(edit, line);
    row.className = 'line' + (line.doubtful ? ' doubtful' : '');
    restore.hidden = true;
    overview();
    countDoubts();
  };
  return row;
}

async function save(line, row, body, key) {
  clearTimeout(pending.get(key)?.timer);
  const id = key.split('/')[0];
  try {
    await api(`/api/books/${id}/fix`, body);
    if (pending.get(key) && body.text === line.text) pending.delete(key);
    line.reviewed = true;
    line.doubtful = false;
    row.classList.remove('doubtful');
    row.classList.add('reviewed');
    row.querySelector('.restore').hidden = false;
    overview();
    countDoubts();
  } catch (e) {
    setStatus('সেভ হয়নি! অ্যাপ চলছে কি না দেখুন।', 'bad');
  }
}

async function flush() {
  for (const item of [...pending.values()]) await item.send();
}

function idle() {
  $('box').hidden = true;
  $('zoom').hidden = true;
  $('tools').classList.add('idle');
}

function show(line) {
  const image = $('image');
  if (!image.complete || !image.naturalWidth) { image.addEventListener('load', () => show(line), {once: true}); return; }
  const [x0, y0, x1, y1] = line.box, box = $('box');
  $('tools').classList.remove('idle');
  box.hidden = false;
  place(box, line.box, 8);
  box.scrollIntoView({block: 'nearest'});
  const zoom = $('zoom'), holder = $('zoomBox');
  zoom.hidden = false;
  zoom.width = x1 - x0 + 40;
  zoom.height = y1 - y0 + 40;
  zoom.getContext('2d').drawImage(image, x0 - 20, y0 - 20, zoom.width, zoom.height, 0, 0, zoom.width, zoom.height);
  // fit the panel, but never so small that the dots cannot be seen
  const scale = Math.max(Math.min(1, (holder.clientWidth - 4) / zoom.width), Math.min(1, 52 / zoom.height));
  zoom.style.width = zoom.width * scale + 'px';
  holder.scrollLeft = line.rtl ? holder.scrollWidth : 0;
}

async function accept() {
  if (!current) return;
  const {line, row} = current;
  const key = `${job}/${page}/${line.idx}`;
  await save(line, row, {page, idx: line.idx, text: line.text}, key);
  const all = [...$('lines').querySelectorAll('.edit')];
  const next = all[all.indexOf(current.edit) + 1];
  if (next) next.focus(); else nextDoubt();
}

async function countDoubts() {
  const data = await api(`/api/books/${job}/doubt?page=0`).catch(() => null);
  if (data) {
    $('left').textContent = data.left ? `সন্দেহ ${bn(data.left)}` : '✓ সন্দেহ নেই';
    $('left').className = 'chip ' + (data.left ? 'bad' : 'good');
  }
}

async function nextDoubt() {
  await flush();
  const data = await api(`/api/books/${job}/doubt?page=${page}&idx=${current ? current.line.idx : -1}`).catch(fail);
  if (!data?.next) { $('left').textContent = '✓ সন্দেহ নেই'; $('left').className = 'chip good'; return; }
  if (data.next.page !== page) await loadPage(data.next.page, data.next.idx);
  else $('lines').querySelector(`[data-idx="${data.next.idx}"] .edit`).focus();
}

for (const [char, name] of [['\u064E','যবর'],['\u0650','যের'],['\u064F','পেশ'],['\u0652','সুকুন'],['\u0651','তাশদীদ'],
    ['\u064B','দুই যবর'],['\u064D','দুই যের'],['\u064C','দুই পেশ'],['\u0670','খাড়া যবর'],['أ','হামযা উপরে'],['إ','হামযা নিচে'],
    ['آ','মাদ্দা'],['ة','গোল তা'],['ى','আলিফ মাকসুরা'],['ﷺ','সাল্লাল্লাহু আলাইহি ওয়াসাল্লাম']]) {
  const mark = char >= '\u064B' && char <= '\u0670';
  const button = el('button', {textContent: mark ? '\u0640' + char : char, title: name});
  button.onmousedown = e => { e.preventDefault(); if (current) document.execCommand('insertText', false, char); };
  $('harakat').append(button);
}

// ---------- find and replace ----------
$('findOpen').onclick = () => { $('findList').replaceChildren(); $('findInfo').textContent = ''; $('replaceGo').disabled = true; $('find').showModal(); };
$('findText').oninput = $('replaceText').oninput = () => { $('replaceGo').disabled = true; };
$('findGo').onclick = async () => {
  await flush();
  const data = await api(`/api/books/${job}/replace`, {find: $('findText').value}).catch(fail);
  if (!data) return;
  const total = data.matches.reduce((n, m) => n + m.count, 0);
  $('findInfo').textContent = `${bn(data.matches.length)} টি লাইনে ${bn(total)} বার পাওয়া গেছে।`;
  $('replaceGo').disabled = !total;
  $('findList').replaceChildren(...data.matches.map(m => {
    const item = el('li', {textContent: `পাতা ${bn(m.page)}: ${m.text}`, dir: 'auto'});
    item.onclick = () => { $('find').close(); loadPage(m.page, m.idx); };
    return item;
  }));
};
$('replaceGo').onclick = async () => {
  const find = $('findText').value, replace = $('replaceText').value;
  if (!confirm(`“${find}” বদলে “${replace}” লেখা হবে, পুরো বইতে। আয়াত বা হাদিস থাকলে আগে দেখে নিন। চালাবেন?`)) return;
  const data = await api(`/api/books/${job}/replace`, {find, replace, apply: true}).catch(fail);
  if (!data) return;
  batch = data.batch;
  $('undoReplace').hidden = false;
  $('replaceGo').disabled = true;
  $('findInfo').textContent = `${bn(data.changed)} টি লাইন বদলানো হয়েছে।`;
  $('findList').replaceChildren();
  loadPage(page);
  countDoubts();
};
$('undoReplace').onclick = async () => {
  const data = await api(`/api/books/${job}/undo-replace`, {batch}).catch(fail);
  if (!data) return;
  $('undoReplace').hidden = true;
  $('findInfo').textContent = `${bn(data.restored)} টি লাইন আগের মতো হয়েছে।`;
  loadPage(page);
  countDoubts();
};

// ---------- Word ----------
const fields = ['width', 'height', 'margin', 'bangla_font', 'bangla_size', 'arabic_font', 'arabic_size', 'honorific', 'mark_doubt'];
const setPreset = preset => fields.forEach(f => {
  const input = $('p_' + f);
  if (input.type === 'checkbox') input.checked = preset[f]; else input.value = preset[f];
});
$('wordOpen').onclick = async () => {
  await flush();
  const data = await api(`/api/books/${job}/preset`).catch(fail);
  if (!data) return;
  for (const id of ['p_bangla_font', 'p_arabic_font'])
    $(id).replaceChildren(...data.fonts.map(f => el('option', {textContent: f})));
  setPreset(data.preset);
  $('saved').replaceChildren(el('option', {textContent: 'বর্তমান', value: ''}), ...Object.keys(data.saved).map(n => el('option', {textContent: n})));
  $('saved').onchange = () => { if ($('saved').value) setPreset(data.saved[$('saved').value]); };
  $('word').showModal();
  refresh();
};
$('make').onclick = async () => {
  await flush();
  const preset = Object.fromEntries(fields.map(f => [f, $('p_' + f).type === 'checkbox' ? $('p_' + f).checked : $('p_' + f).value]));
  try {
    await api(`/api/books/${job}/preset`, {preset, save_as: $('saveAs').value.trim()});
    await api(`/api/books/${job}/export`, {});
  } catch (e) { fail(e); }
  refresh();
};
function showExport(report) {
  const link = $('download');
  link.hidden = !report || report.running || !!report.error;
  $('make').disabled = !!report?.running;
  if (!report) { $('wordInfo').textContent = ''; return; }
  if (report.running) { $('wordInfo').textContent = 'Word তৈরি হচ্ছে… বড় বই হলে কয়েক মিনিট লাগবে।'; return; }
  if (report.error) { $('wordInfo').textContent = 'হলো না: ' + report.error; return; }
  link.href = `/api/books/${job}/download`;
  const notes = [`${bn(report.pages)} পাতার Word তৈরি।`];
  notes.push(report.lost.length ? `সাবধান: এই পাতাগুলোতে লেখা মিলছে না: ${bn(report.lost.join(', '))}` : 'কোনো লেখা বাদ পড়েনি।');
  if (report.unread.length) notes.push(`${bn(report.unread.length)} টি পাতা এখনো পড়া হয়নি।`);
  if (report.unchecked.length) notes.push(`এই পাতাগুলোর মাপ যাচাই করা যায়নি, নিজে দেখে নিন: ${bn(report.unchecked.join(', '))}`);
  if (report.overflow.length) notes.push(`এই পাতাগুলো এক পাতায় ধরেনি: ${bn(report.overflow.join(', '))}`);
  $('wordInfo').textContent = notes.join(' ');
}

// ---------- Claude ----------
const tokens = t => t ? `টোকেন: পাঠানো ${bn(t.input)}, পাওয়া ${bn(t.output)}` : '';
let helpTimer = null, shownChecks = '';

async function openHelp() {
  await flush();
  $('checkPart').hidden = job === null;
  $('checkNone').hidden = job !== null;
  chatTab(job === null || state.error ? 'app' : 'file');
  $('checkInfo').textContent = $('reportInfo').textContent = '';
  shownChecks = null;
  $('help').showModal();
  await Promise.all([job !== null && checkState(), fixState()]);
  clearInterval(helpTimer);
  helpTimer = setInterval(() => {
    if (!$('help').open) return clearInterval(helpTimer);
    if (job !== null) checkState();
    fixState();
  }, 2000);
}

function chatTab(name) {
  for (const [part, tab, key] of [['filePart', 'tabFile', 'file'], ['appPart', 'tabApp', 'app']]) {
    $(part).hidden = key !== name;
    $(tab).setAttribute('aria-selected', key === name);
  }
}

async function checkState() {
  const data = await api(`/api/books/${job}/check`).catch(() => null);
  if (!data) return;
  if (document.activeElement !== $('percent')) $('percent').value = data.percent;
  $('usage').textContent = `পাঠানো হয়েছে ${bn(data.sent)}/${bn(data.limit)} লাইন` + (data.sent ? ` · ${tokens(data.tokens)}` : '');
  const state = data.state;
  $('checkBook').disabled = $('checkPage').disabled = state.running;
  if (state.running) $('checkInfo').textContent = `যাচাই চলছে… ${bn(state.done)}/${bn(state.total)}`;
  else if (state.error) $('checkInfo').textContent = state.error;
  else if (state.tokens) $('checkInfo').textContent = `যাচাই শেষ। এবার ${tokens(state.tokens)}।`;
  const key = JSON.stringify(data.suggestions.map(c => [c.page, c.idx, c.suggestion]));
  if (key !== shownChecks) { shownChecks = key; $('suggestions').replaceChildren(...data.suggestions.map(suggestion)); }
}

function suggestion(c) {
  const same = c.before === c.suggestion;
  const text = el('textarea', {value: c.suggestion, rows: 2, dir: 'auto'});
  const decide = accept => api(`/api/books/${job}/check/decide`, {page: c.page, idx: c.idx, accept, text: text.value})
    .then(async () => { await checkState(); await loadPage(page); countDoubts(); }, fail);
  const yes = el('button', {textContent: same ? 'ঠিক আছে' : 'এটা নাও', className: 'strong', onclick: () => decide(true)});
  const no = el('button', {textContent: 'বাদ দাও', onclick: () => decide(false)});
  const item = el('li', {},
    el('div', {textContent: `পাতা ${bn(c.page)} · ${c.reason}`}),
    el('img', {src: `/api/books/${job}/crop/${c.page}/${c.idx}`, alt: 'লাইনের ছবি'}));
  if (!same) item.append(el('div', {textContent: 'আগে: ' + c.before, dir: 'auto', className: 'before'}));
  if (/[\u0600-\u06FF]/.test(c.before + c.suggestion))
    item.append(el('div', {textContent: 'আরবী আছে। আয়াত বা হাদিস হতে পারে: ছবির সাথে নিজে মিলিয়ে নিন।', className: 'careful'}));
  item.append(text, el('div', {className: 'row'}, yes, no));
  return item;
}

async function startCheck(onlyPage) {
  await flush();
  const body = {page: onlyPage};
  const plan = await api(`/api/books/${job}/check/plan`, body).catch(fail);
  if (!plan) return;
  const over = plan.over ? ` সীমার কারণে ${bn(plan.over)} টি লাইন বাকি থাকবে।` : '';
  if (!plan.lines && !plan.cached) {
    $('checkInfo').textContent = plan.over ? `সীমা শেষ।${over} চাইলে সীমা বাড়ান।` : 'যাচাই করার মতো নতুন কোনো লাইন নেই।';
    return;
  }
  if (plan.lines && !confirm(`${bn(plan.pages)} পাতার ${bn(plan.lines)} টি লাইনের ছবি ও লেখা Claude-এ যাবে।${over} পাঠাবেন?`)) return;
  await api(`/api/books/${job}/check/start`, body).catch(fail);
  checkState();
}

async function fixState() {
  const data = await api('/api/fix').catch(() => null);
  if (!data) return;
  $('fixPlan').disabled = data.running;
  $('fixUndo').hidden = !data.undo;
  $('fixUndo').disabled = data.running;
  $('fixChoice').hidden = $('fixDetails').hidden = !data.plan?.diff;
  if (data.running) $('fixInfo').textContent = 'Claude কাজ করছে… কয়েক মিনিট লাগতে পারে।';
  else if (data.error) $('fixInfo').textContent = data.error;
  else if (data.undone) $('fixInfo').textContent = 'ফিরিয়ে নেওয়া হয়েছে। অ্যাপের জানালা বন্ধ করে Start.command আবার চালান।';
  else if (data.plan) {
    $('fixInfo').textContent = `${data.plan.explanation} (${tokens(data.plan.tokens)})`;
    if ($('fixDiff').textContent !== data.plan.diff) $('fixDiff').textContent = data.plan.diff;
  } else if (data.result)
    $('fixInfo').textContent = data.result.applied ? 'মেরামত হয়েছে, পরীক্ষাগুলো পাস করেছে। অ্যাপের জানালা বন্ধ করে Start.command আবার চালান।'
      : 'বদলটা করে পরীক্ষা ফেল করেছে, তাই আগের অবস্থায় ফিরিয়ে দেওয়া হয়েছে।';
}

$('helpOpen').onclick = openHelp;
$('toastClose').onclick = dismiss;
$('toastOpen').onclick = () => {
  dismiss();
  if (job === notice.job) nextDoubt();
  else if (books.find(b => b.id === notice.job)?.read.length) openBook(notice.job);
};
$('tabFile').onclick = () => chatTab('file');
$('tabApp').onclick = () => chatTab('app');
$('checkBook').onclick = () => startCheck(null);
$('checkPage').onclick = () => startCheck(page);
$('percent').onchange = () => api(`/api/books/${job}/check/limit`, {percent: Number($('percent').value)}).then(checkState, fail);
$('reportGo').onclick = async () => {
  const r = await api(`/api/books/${job}/report`).catch(fail);
  if (!r) return;
  const notes = [`পড়া হয়েছে ${bn(r.read)}/${bn(r.pages)} পাতা।`, `সন্দেহের লাইন বাকি ${bn(r.doubtful_lines)} টি` +
    (r.doubtful_pages.length ? ` (পাতা ${bn(r.doubtful_pages.join(', '))})।` : '।')];
  if (r.unread.length) notes.push(`বাছাই করা পাতার মধ্যে পড়া বাকি: ${bn(r.unread.join(', '))}।`);
  notes.push(r.overflow ? (r.overflow.length ? `Word-এ এক পাতায় ধরেনি: ${bn(r.overflow.join(', '))}।` : 'Word-এ সব পাতা ঠিকমতো ধরেছে।')
    : 'Word-এর হিসাব পেতে আগে Word বানান।');
  $('reportInfo').textContent = notes.join(' ');
};
const act = (path, question) => async () => {
  if (question && !confirm(question)) return;
  await api(path, path.endsWith('plan') ? {problem: $('problem').value} : {}).catch(fail);
  fixState();
};
$('fixPlan').onclick = act('/api/fix/plan', 'সমস্যার বিবরণ আর অ্যাপের শেষ কিছু লগ Claude-এ যাবে। পাঠাবেন?');
$('fixApply').onclick = act('/api/fix/apply');
$('fixCancel').onclick = act('/api/fix/cancel');
$('fixUndo').onclick = async () => {
  if (!confirm('শেষ মেরামতটা ফিরিয়ে নেওয়া হবে। চালাবেন?')) return;
  await api('/api/fix/undo', {}).catch(fail);
  fixState();
};

// ---------- wiring ----------
$('file').onchange = e => upload(e.target.files[0]);
for (const type of ['dragover', 'dragleave', 'drop']) $('drop').addEventListener(type, e => {
  e.preventDefault();
  $('drop').classList.toggle('over', type === 'dragover');
  if (type === 'drop') upload(e.dataTransfer.files[0]);
});
$('home').onclick = home;
$('navHome').onclick = () => $('shelf').scrollTo({top: 0, behavior: 'smooth'});
$('navNew').onclick = () => $('file').click();
$('accept').onmousedown = e => e.preventDefault();
$('accept').onclick = accept;
$('view').onclick = () => { wide = !wide; localStorage.setItem('wide', wide ? '1' : '0'); fit(); };
const rail = open => { $('rail').hidden = !open; $('railOpen').setAttribute('aria-pressed', open); localStorage.setItem('rail', open ? '1' : '0'); };
$('railOpen').onclick = () => rail($('rail').hidden);
rail(localStorage.getItem('rail') !== '0');
$('drop').onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('file').click(); } };
$('pause').onclick = () => api('/api/pause', {}).then(refresh, fail);
$('prev').onclick = () => loadPage(page - 1);
$('next').onclick = () => loadPage(page + 1);
$('page').onchange = () => loadPage(Number($('page').value));
$('doubt').onclick = nextDoubt;
document.querySelectorAll('[data-close]').forEach(b => b.onclick = () => b.closest('dialog').close());
document.addEventListener('keydown', e => {
  if ($('review').hidden || document.querySelector('dialog[open]')) return;
  if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); nextDoubt(); }
  else if (e.key === 'Enter' && !e.shiftKey && e.target.classList.contains('edit')) { e.preventDefault(); accept(); }
});
window.addEventListener('beforeunload', e => { if (pending.size) { flush(); e.preventDefault(); } });
refresh();
timer = setInterval(refresh, 2000);
