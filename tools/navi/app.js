/* The catalog owns the part IDs. The current selection lives in the URL fragment. */
const $ = (id) => document.getElementById(id),
  all = (s) => Array.from(document.querySelectorAll(s));
const esc = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const paths = {
  link: 'M10 13a5 5 0 0 0 7.5.5l3-3A5 5 0 0 0 13.4 3.4L11.7 5M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.6',
  cube: 'M12 2 2.8 7.1v9.8L12 22l9.2-5.1V7.1L12 2ZM3 7.2l9 5 9-5M12 12.2V22M7.5 4.5l9.1 5.1',
  search: 'M19 10.7a8.3 8.3 0 1 1-16.6 0 8.3 8.3 0 1 1 16.6 0ZM17 17l5 5',
  arrow: 'M4 12h16M14 6l6 6-6 6',
  back: 'M20 12H4m6-6-6 6 6 6',
  book: 'M12 6c-2-2-6-2.4-10-1v14c4-1.6 8-1.3 10 1 2-2.3 6-2.6 10-1V5c-4-1.4-8-1-10 1Zm0 0v14',
  alert: 'M10.8 3.4Q12 1 13.2 3.4l9 15.4q.9 2-1.5 2H3.3q-2.4 0-1.5-2zM12 9v4.9m0 3.3v.15',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.3',
  external: 'M14 3h7v7M21 3 10 14M10 5H5a2 2 0 0 0-2 2v12q0 2 2 2h12q2 0 2-2v-5',
  layers: 'M12 2 1.5 7.5 12 13l10.5-5.5L12 2ZM2 12l10 5.3L22 12M2 16.5 12 22l10-5.5',
  x: 'M5 5l14 14M19 5 5 19',
  plus: 'M5 12h14M12 5v14',
  minus: 'M5 12h14',
  chev: 'm6 9 6 6 6-6',
  right: 'm9 6 6 6-6 6',
  fit: 'M3 8V3h5M3 16v5h5M16 3h5v5M16 21h5v-5',
  focus:
    'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM12 1v5m0 12v5M1 12h5m12 0h5M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  list: 'M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1',
  box: 'M3 4h18v16H3zM3 9h18M8 4v16M16 4v16',
  chip: 'M5 5h14v14H5zM9 9h6v6H9z M9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  leg: 'M18 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM9 13a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm-1-2 5-3M9 15l6 6h4',
  rail: 'M3 16 16 3l5 5L8 21H3v-5ZM17 12l-5-5M7 12l5 5M9 10l2 2',
  wire: 'M2 7h5v3H2zM17 15h5v3h-5zM7 8.5h8c6 0 6-6 1-6-4 0-6 18-10 18-5 0-5-4 0-4h11',
  battery: 'M3 6h16v12H3zM22 10v4M7 12h8M11 8v8',
  file: 'M5 2h10l5 5v15H5zM14 2v6h5M9 12h7m-7 4h7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
};
const icon = (k) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k] || paths.cube}"/></svg>`;
all('[data-icon]').forEach((n) => (n.outerHTML = icon(n.dataset.icon)));
const DATA = JSON.parse($('data').textContent),
  { objects: O, catalog: C, guides: G } = DATA;
const occ = new Map(O.map((o) => [o.id, o]));
const parts = Object.keys(C),
  byLine = Object.fromEntries(parts.map((k) => [k, []]));
const legStock = new Map(DATA.legStock.map((v) => [v.id, v]));
const stockFor = (c) => (c.stockIds || []).map((id) => legStock.get(id));
const display = {
  print: '3Dプリント',
  cut: '加工品',
  buy: '購入品',
  board: '基板一式',
  component: '実装部品',
  datum: '参照形状',
  route: '配線経路',
  set: '締結セット',
};
const legs = Object.fromEntries(Object.keys(G.rod.focusByLeg).map((id) => [id, DATA.scopes[id]]));
const defaultLeg = occ.get(G.rod.defaultFocusId).leg;
let chosenLeg = defaultLeg;
const scopes = {
  all: ['機体全体', 'cube', (o) => true],
  ...Object.fromEntries(Object.entries(legs).map(([id, name]) => [id, [name, 'leg', (o) => o.scope === id]])),
  spine: ['胴体フレーム', 'box', (o) => o.scope === 'frame' && ['spine', 'attach'].includes(o.step)],
  mount: [
    '脚と隔壁',
    'leg',
    (o) => o.leg === chosenLeg || o.id === (chosenLeg.startsWith('F') ? 'frame/front_body' : 'frame/rear_body'),
  ],
  deck: ['制御デッキ', 'chip', (o) => o.step === 'deck'],
  PWR1: ['電源基板 PWR1', 'chip', (o) => o.scope === 'power' && o.id.startsWith('power/PWR1')],
  PDB1: ['分配基板 PDB1', 'chip', (o) => o.scope === 'electronics' && o.id.startsWith('electronics/PDB1')],
  cover: ['放熱板とガード', 'layers', (o) => o.step === 'cover'],
  tray: ['電池トレー', 'battery', (o) => o.step === 'tray'],
  body: ['胴体全体', 'box', (o) => !legs[o.scope] && o.kind !== 'route'],
  routes: ['配線経路', 'wire', (o) => o.kind === 'route'],
};
const labels = Object.fromEntries(Object.keys(legs).map((id) => [id, id]));
labels.routes = O.filter(scopes.routes[2]).length;
for (const [board, revision] of Object.entries(DATA.revisions)) labels[board] = 'r' + revision.replace('.', '');
$('boardRevs').textContent = Object.keys(DATA.revisions).map((k) => k + ' ' + labels[k]).join(' · ');
const ids = Object.keys(scopes),
  steps = Object.keys(G);
const stepPicks = Object.fromEntries(steps.map((id) => [id, G[id].defaultFocusId]));
const stepCount = steps.filter((id) => G[id].number).length;
const presets = {
  ...G.rod.focusByLeg,
  all: stepPicks.rod,
  spine: stepPicks.spine,
  get mount() { return G.attach.focusByLeg[chosenLeg]; },
  deck: stepPicks.deck,
  PWR1: stepPicks.pwr,
  PDB1: stepPicks.pdb,
  cover: stepPicks.cover,
  tray: stepPicks.tray,
  body: 'frame/front_body',
  routes: stepPicks.wire,
};
const tones = ['#d86b2d', '#16796a', '#456c94'];
const mainAngles = {
  all: [2.66, 0.34],
  FL: [2.88, 0.16],
  FR: [0.28, 0.16],
  RL: [2.75, 0.18],
  RR: [0.35, 0.18],
  spine: [2.55, 0.35],
  mount: [2.49, 0.26],
  deck: [0.28, 0.86],
  PWR1: [0.31, 0.94],
  PDB1: [0.31, 0.94],
  tray: [2.45, 0.38],
  body: [2.44, 0.37],
  cover: [0.4, 0.49],
  routes: [0.49, 0.72],
};
const angles = {
  front: [Math.PI * 0.5, 0],
  left: [Math.PI, 0],
  top: [0, Math.PI * 0.5],
  bottom: [0, -Math.PI * 0.5],
};
let current = 'all',
  active = occ.get(presets.all),
  sel = active.lines[0],
  mode = 'part',
  nav = 'tree',
  guideId = 'rod',
  solo = '',
  renderer = null,
  boardView = 'iso',
  pickOpen = '',
  ready = false,
  no3d = false;
for (const o of O) if (o.kind !== 'datum') for (const k of o.lines) byLine[k].push(o);
const $info = $('info'),
  $nav = $('navigator'),
  $query = $('search'),
  isSmall = () => matchMedia('(max-width:950px)').matches;
const idsByScope = Object.fromEntries(ids.map((k) => [k, O.filter(scopes[k][2])]));
function rememberLeg(leg) {
  if (!Object.hasOwn(legs, leg)) return;
  chosenLeg = leg;
  labels.mount = leg;
  idsByScope.mount = O.filter(scopes.mount[2]);
}
rememberLeg(chosenLeg);
const nameOf = (k) => (C[k].kind === 'component' ? k + ' · ' + C[k].mpn : C[k].name);
const normalize = (t) =>
  t
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[×✕]/g, 'x')
    .replace(/[\s/_.・\-]/g, '');
const bundles = DATA.wiring.items;
const wireStockName = (type) => ({
  heat24: '耐熱', signal24: '操作・監視', pair24: 'CAN', vh22: '制御電源', pd20: 'PD1入力',
  power12: '電池・機体側', power14: '回生抵抗', power16: '電源・予備充電',
})[type];
const wireLinks = (w) => w.sources.flatMap((k) => DATA.wiring.sources[k]);
const wireText = (w) => [
  w.title, w.how, w.candidate, w.leg, legs[w.leg], ...w.routes, w.start, w.end, w.left, w.right,
  w.mm + 'mm', ...(w.markers || []), ...w.ends.flat(), ...w.ends.map((e) => 'AWG' + e[3] + ' ' + wireGauge(e[3])),
  ...wireLinks(w).map((r) => r.label), ...w.stock.map(wireStockName),
].join(' ');
const byRoute = Object.fromEntries(
  parts.filter((k) => C[k].kind === 'route').map((k) => [k, bundles.filter((w) => w.routes.includes(C[k].name))]),
);
const lookup = Object.fromEntries(
  parts.map((k) => [
    k,
    normalize(
      [
        k,
        C[k].name,
        C[k].spec,
        C[k].mpn,
        C[k].value,
        C[k].package,
        C[k].note,
        ...(byRoute[k] || []).map(wireText),
        ...stockFor(C[k]).map((v) => [v.name, v.supplier, v.code].join(' ')),
        ...byLine[k].map((o) => o.title + ' ' + o.id + ' ' + o.loc),
      ].join(' '),
    ),
  ]),
);
$('view').innerHTML = ids.map((k) => `<option value="${k}">${scopes[k][0]}</option>`).join('');
function pressed(el, v) {
  el.setAttribute('aria-pressed', String(!!v));
}
function listOpen(focus = false) {
  if (!isSmall()) return;
  $('browser').classList.add('open');
  $('shade').hidden = false;
  document.body.style.overflow = 'hidden';
  $('details').inert = true;
  document.querySelector('.stage').inert = true;
  if (focus) $query.focus();
  else $('closeList').focus();
}
function listClose() {
  const prev = $('browser').classList.contains('open');
  $('browser').classList.remove('open');
  $('shade').hidden = true;
  document.body.style.overflow = '';
  $('details').inert = false;
  document.querySelector('.stage').inert = false;
  if (prev) $('openList').focus({ preventScroll: true });
}
function gotoTopOnMobile() {
  if (matchMedia('(max-width:700px)').matches) window.scrollTo({ top: 0, behavior: 'instant' });
}
function setNav(n) {
  nav = n;
  $query.value = '';
  updateNav(true);
  if (n === 'guide' && mode !== 'step') goGuide(guideId, false);
  else if (n !== 'guide' && mode === 'step') showDetails();
}
function suggested(o) {
  if (!o) return 'all';
  if (legs[o.scope]) return o.scope;
  if (o.step === 'attach') return 'mount';
  return ['spine', 'deck', 'PWR1', 'PDB1', 'cover', 'tray', 'routes'].find((id) => scopes[id][2](o)) || 'body';
}
function groupName(o) {
  return o.title + (o.kind === 'datum' ? ' 〈参照〉' : '');
}
function rowButton(o) {
  const k = o.lines[0],
    entry = C[k];
  const detail =
    o.kind === 'component'
      ? (entry.side === 'Top' ? '表面' : '裏面') + ' · ' + entry.mount
      : o.kind === 'route'
        ? '区間 ' + entry.mm + ' mm · ' + entry.spec
        : o.id.split('/').slice(1).join('/');
  return `<button class="partRow" data-occ="${esc(o.id)}" aria-pressed="${active === o}"><span class="name">${esc(groupName(o))}<small>${esc(detail)}</small></span></button>`;
}
function catalogButton(k) {
  const c = C[k];
  return `<button class="partRow" data-line="${esc(k)}" aria-pressed="${sel === k}"><span class="name">${esc(nameOf(k))}<small>${esc(c.kind === 'component' ? c.spec + ' · ' + (c.side === 'Top' ? '表面' : '裏面') : c.kind === 'route' ? c.spec : k + ' · ' + (byLine[k].length ? display[c.kind] : '形状なし'))}</small></span><span class="code">${c.kind === 'component' ? (c.status === 'Check' ? '要照合' : '') : c.kind === 'route' ? esc(c.mm) + ' mm' : '× ' + c.qty}</span></button>`;
}
function filterRows(k) {
  const c = C[k];
  switch ($('category').value) {
    case 'buy':
      return ['buy', 'board'].includes(c.kind);
    case 'none':
      return !byLine[k].length;
    case 'make':
      return ['cut', 'print'].includes(c.kind);
    case 'shops':
      return c.kind === 'buy' && (
        c.urls.some((a) => ['販売候補', '型番選択'].includes(a[0])) ||
        stockFor(c).some((v) => ['販売候補', '寸法指定'].includes(v.route))
      );
    case 'pwr':
      return c.board === 'PWR1';
    case 'pdb':
      return c.board === 'PDB1';
    case 'pending':
      return c.status === 'Check';
    case 'wire':
      return c.kind === 'route';
    default:
      return true;
  }
}
function updateNav(reset = false) {
  const top = $nav.scrollTop,
    q = $query.value.trim(),
    query = normalize(q),
    tokens = q.split(/\s+/).map(normalize);
  all('[data-tab]').forEach((el) => pressed(el, nav === el.dataset.tab && !q));
  $('categoryBox').hidden = nav !== 'list' || !!q;
  $('browseTitle').textContent = q
    ? '全体を検索'
    : nav === 'tree'
      ? '部品を探す'
      : nav === 'guide'
        ? '組立順で見る'
        : '部品表を見る';
  let html = '';
  const heading = (title, first = false) =>
    `<div class="groupLabel${first ? ' first' : ''}">${esc(title)}</div>`;
  if (q || nav === 'list') {
    let found = parts.filter((k) => (q ? tokens.every((t) => lookup[k].includes(t)) : filterRows(k)));
    if (q) {
      const exact = parts.filter(
        (k) =>
          [k, C[k].mpn, C[k].name].some((t) => t && normalize(t) === query) ||
          byLine[k].some((o) => normalize(o.id) === query),
      );
      if (exact.length) found = exact;
      else if (/^(pwr1|pdb1)[a-z]+\d+$/.test(query)) found = [];
      const score = (k) =>
        [k, C[k].name, C[k].mpn].some((r) => r && normalize(r) === query)
          ? 0
          : normalize(nameOf(k)).includes(query)
            ? 1
            : byLine[k].some((o) => normalize(o.id) === query)
              ? 0
              : 2;
      found.sort((a, b) => score(a) - score(b));
    }
    html += heading((q ? '検索結果' : '表示中') + '　' + found.length + ' 件', true);
    if (!found.length)
      html += '<p class="empty">一致する部品がありません。<br>例　RS02、膝ロッド、PWR1 D2</p>';
    html += found.map(catalogButton).join('');
  } else if (nav === 'guide') {
    html += heading('脚ユニット ・ ' + legs[chosenLeg], true);
    for (const k of steps) {
      if (k === 'spine') html += heading('胴体・電装の取付');
      if (k === 'wire') html += heading('各工程で参照');
      const step = G[k];
      html += `<button class="stepRow" aria-pressed="${guideId === k}" data-step="${k}"><span class="num">${step.number ? String(step.number).padStart(2, '0') : icon('wire')}</span>${esc(step.title)}</button>`;
    }
    html +=
      '<p class="fine empty">要点の抜粋です。作業前に各工程の原文と安全上の注意を確認してください。</p>';
  } else {
    for (const k of ids) {
      if (k === 'FL') html += heading('脚ユニット');
      if (k === 'spine') html += heading('胴体と電装');
      const [title, glyph] = scopes[k],
        on = current === k;
      const lastMark = k === 'all' ? '' : icon(on ? 'chev' : 'right');
      html += `<button class="treeButton" data-scope="${k}" aria-pressed="${on}">${icon(glyph)}<span>${title}</span><span class="grow"></span>${labels[k] ? `<span class="small">${labels[k]}</span>` : ''}${lastMark}</button>`;
      if (on && k !== 'all' && pickOpen === k)
        html += `<div class="subList">${idsByScope[k].map(rowButton).join('')}</div>`;
    }
  }
  $nav.innerHTML = html;
  $nav.scrollTop = reset ? 0 : top;
}
function revealNav() {
  const e =
    $nav.querySelector('button.partRow[aria-pressed=true],button.stepRow[aria-pressed=true]') ||
    $nav.querySelector('.treeButton[aria-pressed=true]');
  if (!e || $query.value) return;
  const r = e.getBoundingClientRect(),
    v = $nav.getBoundingClientRect();
  if (r.top < v.top || r.bottom > v.bottom) $nav.scrollTop += r.top - v.top - Math.min(v.height * 0.28, 98);
}
function focusedObject(k) {
  const items = byLine[k],
    q = normalize($query.value);
  if (q) {
    const match = items.find((o) => normalize(o.id) === q) || items.find((o) => normalize(o.title) === q);
    if (match) return match;
    const where = Object.keys(legs).find(
      (l) =>
        q.includes(normalize(legs[l])) || new RegExp('(^|[ /])' + l + '([ /]|$)', 'i').test($query.value),
    );
    if (where && items.some((o) => o.scope === where)) return items.find((o) => o.scope === where);
    if (stockFor(C[k]).some((v) => normalize(v.code) === q)) {
      return items.find((o) => legs[o.scope] && o.scope === active?.scope) || items.find((o) => legs[o.scope]);
    }
  }
  const near = active && legOf(active);
  return (
    items.find((o) => o === active) ||
    items.find((o) => near && legOf(o) === near && o.step === active.step) ||
    items.find((o) => near && legOf(o) === near) ||
    items.find((o) => o.scope === active?.scope) ||
    items.find(scopes[current][2]) ||
    items[0] ||
    null
  );
}
function legOf(o) {
  return o?.leg;
}
function showLine(k) {
  if (!Object.hasOwn(C, k)) return;
  const obj = focusedObject(k);
  if (nav === 'guide') nav = 'tree';
  if (
    $query.value &&
    !Array.from($nav.querySelectorAll('button[data-line]')).some((b) => b.dataset.line === k)
  )
    $query.value = '';
  if (nav === 'list' && !filterRows(k)) $('category').value = 'all';
  if (!obj) {
    if (current === 'routes' || solo) {
      current = 'all';
      boardView = 'iso';
      setSpread(0, false);
    }
    sel = k;
    active = null;
    mode = 'part';
    guideId = C[k].guide;
    solo = '';
    nav = 'list';
    finishSelection(true);
    return;
  }
  const kind = C[k].kind,
    sc = suggested(obj);
  const focus = kind === 'component' || kind === 'route';
  const v = current !== 'all' && scopes[current][2](obj) && !focus ? current : sc;
  if (nav === 'tree') pickOpen = v;
  selectObj(obj, { scope: v, part: k, fit: true });
}
function chooseScope(k) {
  if (!Object.hasOwn(scopes, k)) return;
  if (current === k && nav === 'tree' && k !== 'all' && !solo && !$query.value) {
    pickOpen = pickOpen === k ? '' : k;
    updateNav();
    return;
  }
  const obj =
    active && scopes[k][2](active) && (k !== 'all' || active.kind !== 'route') ? active : occ.get(presets[k]);
  pickOpen = k;
  $query.value = '';
  nav = 'tree';
  selectObj(obj, { scope: k, fit: true });
}
function preferredAngle() {
  if (!['PWR1', 'PDB1'].includes(current)) return 'iso';
  return active?.kind === 'component' && C[sel].side === 'Bottom' ? 'bottom' : 'top';
}
function selectObj(obj, { scope = current, part = obj.lines[0], fit = false, keep = false } = {}) {
  const prior = current;
  active = obj;
  rememberLeg(obj.leg);
  current = scope;
  sel = part;
  if (!scopes[current][2](obj)) current = suggested(obj);
  if (!keep) {
    mode = 'part';
    guideId = obj.step;
  }
  const wasSolo = !!solo;
  solo = '';
  if (prior !== current && nav === 'tree') pickOpen = current;
  if (prior !== current || fit) setSpread(0, false);
  if (fit || prior !== current || wasSolo) boardView = preferredAngle();
  finishSelection(fit || prior !== current || wasSolo);
}
function goGuide(k, move = true) {
  if (!Object.hasOwn(G, k)) return;
  const same = active?.stepIds.includes(k) && active?.kind !== 'datum';
  if (!same) active = occ.get(G[k].focusByLeg[chosenLeg] || stepPicks[k]);
  rememberLeg(active.leg);
  guideId = k;
  mode = 'step';
  if (!same || !active.lines.includes(sel)) sel = active.lines[0];
  solo = '';
  const v = suggested(active);
  if (move || current === 'all' || !scopes[current][2](active)) current = v;
  boardView = preferredAngle();
  setSpread(0, false);
  pickOpen = current;
  finishSelection(true);
}
function finishSelection(fit) {
  listClose();
  updateNav();
  revealNav();
  detail();
  draw(fit);
  syncURL();
  gotoTopOnMobile();
  $('live').textContent = mode === 'step' ? G[guideId].title : nameOf(sel);
}
