// Local bench record. Supplier URLs open on demand. No telemetry or synchronization.
const $ = (id) => document.getElementById(id);
const $$ = (q, root = document) => Array.from(root.querySelectorAll(q));
const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
  );
const D = JSON.parse($('dataset').textContent);
const indexBy = (list, prop = 'id') => new Map(list.map((t) => [t[prop], t]));
const parts = indexBy(D.objects),
  supplies = indexBy(D.stock),
  prints = indexBy(D.print),
  metals = indexBy(D.metal);
const groups = indexBy(D.steps),
  tests = indexBy(D.tests, 'code'),
  tasks = D.steps.flatMap((g) => g.tasks),
  taskBy = indexBy(tasks);
const leg = D.objects.filter((o) => o.id.startsWith('FL/'));
const seq = [
  ['start', 'はじめに', 'start'],
  ['stock', '部材をそろえる', 'cart'],
  ['trial', '試験片を作る', 'plate'],
  ['print', '脚を造形する', 'print'],
  ['metal', '金属部品と治具', 'cut'],
  ...D.steps.map((g) => [g.id, g.title, 'bolt']),
  ['inspect', '寸法を記録する', 'ruler'],
  ['summary', '記録をまとめる', 'save'],
];
const navNames = new Map(seq.map((a) => a.slice(0, 2)));
const numbered = (n) => String(n).padStart(2, '0');
const pinSites = Array.from(new Set(tests.get('M02').fields.map((f) => f.point)));
const fieldKeys = [
  'notes',
  'type',
  'date',
  'person',
  'condition',
  'log',
  'basis',
  'status',
  'issue',
  'reviewer',
];
const marks = ['未判定', '要見直し', '照合済み'];
const preliminary = [
  ['support', '電池・USB・外部電源などの給電元を隔離し、脚を支持できる作業台と落下防止具を用意した。'],
  ['tools', 'ノギス、深さを測れる器具、ねじに合う工具と、端子カバーを用意した。'],
  ['scope', 'FL用の内ヨークLと下腿Lを確認し、隔壁への取り付けと通電を今回の作業から外した。'],
];
const firstRun = [
  ['testRoof', 'J04の天井を見て、垂れや割れと外壁厚を確認した。'],
  ['testFit', 'J03で座、軸受とインサートのはめ合いを確認した。'],
];
const ticks = [...preliminary, ...firstRun]
  .map((v) => v[0])
  .concat([...prints.keys(), ...metals.keys(), ...taskBy.keys()]);
const emptyData = () => ({
  schema: D.version,
  design: D.edition,
  job: D.plateHash,
  page: 'start',
  sub: '',
  buy: Object.fromEntries(D.stock.map((r) => [r.id, 0])),
  done: Object.fromEntries(ticks.map((k) => [k, false])),
  reports: Object.fromEntries(
    D.tests.map((row) => [
      row.code,
      Object.fromEntries(
        [...fieldKeys, ...row.fields.map((f) => f.id)].map((k) => [k, k === 'status' ? marks[0] : '']),
      ),
    ]),
  ),
});
const need = (r) => r.qty + r.extra;
const normalize = (s) =>
  s
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[×✕]/g, 'x')
    .replace(/[ \s.・_/‐―-]/g, '');
const isoStamp = () => {
  const d = new Date();
  return [d.getFullYear(), numbered(d.getMonth() + 1), numbered(d.getDate())].join('-');
};
const incompleteNumeric = (s) =>
  !s.trim() ||
  !/^(?:\d{1,4}(?:\.\d{0,4})?|\.\d{1,4})$/.test(s.normalize('NFKC').trim()) ||
  !Number.isFinite(Number(s.normalize('NFKC')));
const readNumber = (s) => (incompleteNumeric(s) ? null : Number(s.normalize('NFKC')));
const actualValue = (v) => (v === null ? '—' : Number(v.toFixed(4)).toString());
const signed = (v) => (v === null ? '—' : (v >= 0.00005 ? '+' : '') + actualValue(v));
function compare(code, r) {
  const v = (key) => readNumber(r[key]),
    ans = [];
  function output(msg, fields, calc, diff = false) {
    const input = fields.split(' ').map(v);
    if (input.includes(null)) return;
    const n = Number(calc(...input).toFixed(4));
    ans.push([msg, (diff ? signed(n) : actualValue(n)) + ' mm', n]);
  }
  switch (code) {
    case 'M01':
      output('J03 M3深さ − TEC最小6.8', 'm3depth', (n) => n - 6.8, true);
      output('J03 M6深さ − TEC最小14', 'm6depth', (n) => n - 14, true);
      break;
    case 'M02':
      for (const tag of pinSites) {
        output(
          tag + ' モーター側の穴底まで',
          tag + 'motorD ' + tag + 'pinL ' + tag + 'stick',
          (d, l, s) => d - l + s,
        );
        output(tag + ' 受け側の穴底まで', tag + 'seatD ' + tag + 'stick', (d, s) => d - s);
      }
      break;
    case 'M03':
      output('二面幅の差（座 − M01）', 'pocket width', (w, b) => w - b, true);
      break;
    case 'M04':
      output('平底と仮定した残り厚さ', 'thick headD pinD', (t, h, p) => t - h - p);
      break;
    case 'M05':
      output('締結後 − 設計芯間180', 'after', (x) => x - 180, true);
      output('締結後 − 締結前', 'after before', (a, b) => a - b, true);
      output('締結後 − 治具実測', 'after jig', (a, b) => a - b, true);
      break;
    case 'M06': {
      const chain = 'inner in608 collar out608 outer05 outer10';
      const sum = (...ns) => ns.reduce((x, y) => x + y, 0);
      output('内輪側の積層合計', chain, sum);
      output('合計 − 公称20.0', chain, (...ns) => sum(...ns) - 20, true);
      output('頬の内幅 − 積層合計', 'gap ' + chain, (g, ...ns) => g - sum(...ns), true);
      break;
    }
    case 'M07':
      output('突出 − 座の厚さ', 'stud seat', (p, s) => p - s);
      output('足先 M6深さ − TEC最小14', 'pilotDepth', (n) => n - 14, true);
      break;
  }
  return ans;
}
function invalidInputs(code, r) {
  return tests.get(code).fields.filter((f) => r[f.id] !== '' && incompleteNumeric(r[f.id]));
}
function outstanding(code, r) {
  if (invalidInputs(code, r).length) return '数値を確認';
  const missing = [];
  if (!r.notes.trim() && !tests.get(code).fields.some((f) => readNumber(r[f.id]) !== null))
    missing.push('実測値か所見');
  if (!r.status || r.status === '未判定') missing.push('判定');
  if (r.status === '照合済み') {
    for (const [k, label] of [
      ['type', '型式・版'],
      ['date', '日付'],
      ['person', '記録者'],
      ['condition', '条件'],
      ['basis', '判定基準の出典'],
      ['reviewer', '確認者'],
    ])
      if (!r[k].trim()) missing.push(label);
    if (!tests.get(code).fields.every((f) => readNumber(r[f.id]) !== null)) missing.push('未記入の寸法');
  }
  if (r.status === '要見直し' && !r.issue.trim()) missing.push('見直し点');
  return missing.join('・');
}
function statusOf(code) {
  const row = state.reports[code];
  if (invalidInputs(code, row).length) return '数値を確認';
  if (row.status !== '未判定' && outstanding(code, row)) return '記入途中';
  return row.status;
}
function readState(input) {
  if (typeof input !== 'string' || input.length > 240000) throw Error('記録ファイルのサイズが不正です。');
  let data;
  try {
    data = JSON.parse(input);
  } catch {
    throw Error('製作ナビで保存したJSONを指定してください。');
  }
  const example = emptyData();
  if (!data || data.schema !== example.schema || data.design !== example.design || data.job !== example.job)
    throw Error('設計版・造形データまたは保存形式が違います。現在の作業記録は保持しました。');
  const reject = () => {
    throw Error('記録の形式や値に誤りがあります。現在の作業記録は保持しました。');
  };
  function match(obj, sample) {
    if (typeof sample !== 'object') {
      if (typeof obj !== typeof sample) reject();
      return;
    }
    if (
      obj === null ||
      Array.isArray(obj) ||
      typeof obj !== 'object' ||
      Object.keys(obj).length !== Object.keys(sample).length
    )
      reject();
    for (const k of Object.keys(sample)) {
      if (!Object.hasOwn(obj, k)) reject();
      match(obj[k], sample[k]);
    }
  }
  match(data, example);
  if (
    !navNames.has(data.page) ||
    !(
      sections.some((s) => s.page === data.page && s.sub === data.sub) ||
      (data.page === 'stock' && supplies.has(data.sub))
    )
  )
    reject();
  for (const n of Object.values(data.buy)) if (!Number.isSafeInteger(n) || n < 0 || n > 99999) reject();
  for (const [code, r] of Object.entries(data.reports)) {
    const fields = new Set(tests.get(code).fields.map((f) => f.id));
    if (!marks.includes(r.status)) reject();
    for (const [k, v] of Object.entries(r)) {
      if (v.length > (fields.has(k) ? 12 : longText(k) ? 700 : 128) || v.includes('\u0000')) reject();
    }
    if (r.date && !validDay(r.date)) reject();
  }
  return data;
}
function longText(k) {
  return ['notes', 'condition', 'issue'].includes(k);
}
function validDay(value) {
  return (
    /^(?!0000)\d{4}-\d\d-\d\d$/.test(value) &&
    !Number.isNaN(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value
  );
}
const storeName = 'tokoguma-bench:' + D.version + ':' + D.edition;
let mirror = null,
  canSave = true,
  collision = false;
let state = emptyData();
let lastNotice = '';
function saveStatus() {
  const label = collision
    ? '別の記録あり・JSONで保存'
    : canSave
      ? 'このブラウザーに自動保存'
      : '自動保存なし・JSONで保存';
  $('saveHint').textContent = label;
  document.body.classList.toggle('noSave', !canSave || collision);
  $$('.storageDetail').forEach((el) => (el.textContent = label));
  const mini = $('saveAlert');
  if (mini) mini.hidden = canSave && !collision;
}
function loadLocal() {
  try {
    mirror = localStorage.getItem(storeName);
    if (mirror !== null) state = readState(mirror);
  } catch {
    canSave = false;
    lastNotice = '保存済みデータを開けません。記録はJSONで退避できます。';
  }
  saveStatus();
}
function persist(force = false) {
  if (force) {
    collision = false;
    canSave = true;
  }
  if (!canSave || collision) return;
  try {
    const storage = localStorage;
    if (!force && storage.getItem(storeName) !== mirror) {
      collision = true;
      saveStatus();
      notify('別画面で変更されています。上書きを止めました。JSONで手元の記録を保存してください。');
      return;
    }
    const s = JSON.stringify(state);
    storage.setItem(storeName, s);
    mirror = s;
  } catch {
    canSave = false;
    notify('自動保存できません。資料からJSONを保存してください。');
  }
  saveStatus();
}
function safeText(val) {
  let s = String(val ?? '');
  // Never let user-entered notes become a spreadsheet formula.
  if (/^[\s\u0000-\u001f]*[=+@\-\uFF1D\uFF0B\uFF20\uFF0D]/.test(s) || /^[\r\n\t]/.test(s)) s = "'" + s;
  return '"' + s.replaceAll('"', '""') + '"';
}
function downloadFile(file, name) {
  const link = document.createElement('a'),
    u = URL.createObjectURL(file);
  link.href = u;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(u), 20000);
}
function csvFile(rows, name) {
  const text = '\uFEFF' + rows.map((r) => r.map(safeText).join(',')).join('\r\n') + '\r\n';
  downloadFile(new Blob([text], { type: 'text/csv;charset=utf-8' }), name + '.csv');
}
function listCsv(onlyMissing) {
  const list = [['手元数', '不足数', '参考購入パック数', ...D.orderHeader]];
  D.stock.forEach((r, i) => {
    const count = state.buy[r.id],
      diff = Math.max(0, need(r) - count);
    if (!onlyMissing || diff)
      list.push([count, diff, r.pack ? Math.ceil(diff / r.pack) : diff ? '要確認' : 0, ...D.orderRows[i]]);
  });
  if (list.length === 1) {
    notify('数量が不足している品目はありません。');
    return;
  }
  csvFile(list, onlyMissing ? 'FL-shortage' : 'FL-stock-counts');
}
function testCsv() {
  const list = [D.headers];
  for (const row of D.tests) {
    const rec = state.reports[row.code];
    const measurements = row.fields
      .filter((f) => rec[f.id] !== '')
      .map(
        (f) =>
          (f.point ? f.point + ' ' : '') +
          f.title +
          ' ' +
          (incompleteNumeric(rec[f.id]) ? '数値要確認 ' : '') +
          rec[f.id] +
          ' mm',
      );
    const sums = compare(row.code, rec).map(([s, n]) => s + ' ' + n);
    const verdict = statusOf(row.code);
    list.push([
      row.code,
      row.stage,
      row.item,
      row.hint,
      rec.type,
      rec.date,
      rec.person,
      'FL単体 ' + rec.condition,
      [...measurements, ...sums, rec.notes].filter(Boolean).join(' / '),
      rec.log,
      rec.basis,
      marks.includes(verdict) ? verdict : '未判定',
      rec.issue,
      rec.reviewer,
    ]);
  }
  csvFile(list, 'FL-checks');
}
function progress(page) {
  const t = (keys) => [keys.filter((k) => state.done[k]).length, keys.length];
  switch (page) {
    case 'start':
      return t(preliminary.map((x) => x[0]));
    case 'stock':
      return [D.stock.filter((x) => state.buy[x.id] >= need(x)).length, D.stock.length];
    case 'trial':
      return t([...D.print.slice(0, 2).map((i) => i.id), ...firstRun.map((i) => i[0])]);
    case 'print':
      return t(D.print.slice(2).map((i) => i.id));
    case 'metal':
      return t([...metals.keys()]);
    case 'inspect':
      return [D.tests.filter((r) => statusOf(r.code) === '照合済み').length, D.tests.length];
    case 'summary':
      return [0, 0];
    default:
      return t(groups.get(page).tasks.map((i) => i.id));
  }
}
