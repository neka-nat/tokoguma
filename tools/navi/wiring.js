/* The CAD has one object per segment. The preparation list joins wires that
   stay continuous through a change of outer sleeve. Quantities are per robot. */
const wireDialog = $('wiring'),
  wireQuery = $('wireSearch'),
  wireHow = $('wireHow'),
  wireResults = $('wireResults');
const wireById = Object.fromEntries(bundles.map((w) => [w.id, w]));
const routePart = (id) => C['wire/' + id];
function wireGauge(awg) {
  return awg === 'USB' ? 'USB 2.0' : awg + ' AWG';
}
const wireLength = (w) => w.mm + (w.toleranceMm ? '±' + w.toleranceMm : '') + ' mm';
const wireCodes = (w) => w.routes.join(' ＋ ');
const held = (w) => w.id === 'W10_pack';
const stockUse = (w, i) => w.excluded ? w.excluded + '・集計外' : wireStockName(w.stock[i]);
const unique = (items) => [...new Set(items)];
function wireSizes(w) {
  const sizes = {};
  for (const [, , , awg] of w.ends) sizes[awg] = (sizes[awg] || 0) + 1;
  return Object.entries(sizes).map(([awg, n]) => wireGauge(awg) + ' × ' + n + '本').join(' ＋ ');
}
function wireMethod(w) {
  const style = held(w) ? 'hold' : w.how === '自作・外注' ? 'make' : 'buy';
  return `<span class="wireMethod ${style}">${esc(w.how)}</span>`;
}
function wireSummary(w) {
  return `<b>${esc(wireLength(w))}</b> <span>${esc(wireSizes(w))}</span>`;
}
function wireJump(w) {
  return `<button class="wireJump" data-line="wire/${esc(w.id)}"><span>${esc(w.id)}　${esc(w.title)}</span><span>${esc(wireLength(w))}${icon('right')}</span></button>`;
}
function wireMenu() {
  return `<button class="wireMenu" data-wiring aria-haspopup="dialog">${icon('wire')} 配線一覧・1台分の材料 ${icon('right')}</button>`;
}
function connectedWires(key, obj) {
  let items;
  if (obj && (['motor', 'RD', 'TS', 'feed_link', 'W10'].includes(key) || obj.kind === 'datum')) {
    const id = obj.id.replace(/_mated$/, '');
    items = bundles.filter((w) => Object.values(w.places).includes(id));
  } else if (C[key].kind === 'board') {
    items = bundles.filter((w) => [w.start, w.end].some((t) => t.startsWith(key + ' ')));
  } else {
    items = bundles.filter((w) => w.parts.includes(key));
  }
  if (!items.length) return '';
  const links = items.map(wireJump).join('');
  return items.length > 5
    ? `<details class="wireGroup"><summary>関連する配線　${items.length}件</summary>${links}</details>`
    : heading('関連する配線') + links;
}
function wireShopLinks(items) {
  const links = new Map();
  for (const w of items) {
    for (const source of wireLinks(w)) {
      const {kind, label, url, note} = source;
      links.set(url, [kind, label, url, note]);
    }
  }
  const title = held(items[0]) ? '仕様の確認・手配保留' : '購入先・資料';
  return `<div id="wireShops" tabindex="-1">${urls({urls: [...links.values()]}, title)}</div>`;
}
function wireConnections(entries) {
  const places = Object.assign({}, ...entries.map((w) => w.places));
  const buttons = Object.entries(places).map(([end, id]) =>
    `<button data-place="${esc(id)}">${esc(end)}${icon('right')}</button>`);
  return heading('接続先の取付位置') + `<div class="along">${buttons.join('')}</div>`;
}
function matchingWires(w) {
  const other = bundles.filter((v) => {
    if (w === v) return false;
    if (w.id.startsWith('feed_')) return v.id.startsWith('feed_') && v.leg === w.leg;
    if (w.id.startsWith('W10')) return v.id.startsWith('W10');
    if (w.id.startsWith('W16')) return v.id.startsWith('W16');
    if (w.id === 'W18') return v.id.startsWith('W18_') || ['TS_A', 'TS_F'].includes(v.id);
    if (w.id.startsWith('W18_')) return v.id === 'W18';
    if (w.id.startsWith('TS_')) return v.id === 'W18' ||
      (v.id.startsWith('TS_') && Object.values(w.places).some((p) => Object.values(v.places).includes(p)));
    return false;
  });
  return other.length ? heading('つながる配線') + other.map(wireJump).join('') : '';
}
function wireDetails(c) {
  const entries = byRoute[c.id],
    first = entries[0],
    fork = first.routes.length > 1,
    siblings = fork ? byRoute['wire/' + first.routes[1]] : entries;
  const metadata = unique(entries.flatMap((w) => w.parts)).filter(
    (key) => !['motor', 'feed_link', 'RD', 'TS', 'W10'].includes(key));
  const title = entries.length > 1 ? 'HAAへ・共通区間' : first.title;
  let h = `<div class="eyebrow"><span class="kind route">配線経路</span>${esc(first.leg ? legs[first.leg] : '')}${wireMethod(first)}</div>
    <h2>${esc(c.name)}</h2><div class="wireLead">${esc(title)}<button data-shops>${held(first) ? '仕様の確認' : '購入先・資料'}${icon('right')}</button></div>`;
  for (const w of entries) {
    const length = w.routes.map((id) => routePart(id).mm).join(' ＋ ');
    h += `<div class="wireBox"><div>${esc(w.start)} → ${esc(w.end)}</div>
      <div class="wireMeasure">${wireSummary(w)}</div>`;
    if (fork) h += small(wireCodes(w) + '　' + length + ' mm');
    h += '</div>';
  }
  if (fork) {
    h += note('splitは外装の分かれ目で、ここでは切りません。共通区間W1の長さを電源・CANの各線に一度ずつ含めます。');
  }
  for (const w of entries) {
    if (held(w)) h += warn(w.note);
    h += row(w.start, w.left, 'value');
  }
  h += row(first.end, entries.length > 1 ? first.right.split('（')[0] + '（電源・CAN共用）' : first.right, 'value');
  if (first.candidate) h += row(first.id === 'W13' ? '使用線' : '候補品', first.candidate, 'value');
  if (!held(first)) h += note(first.note);
  if (entries.length > 1) h += small('Hubのポート割り当て、相手端子の品番とピン順は未確定です。');
  if (fork || first.id.startsWith('W2_') || first.id.startsWith('W3_'))
    h += small('1脚の接続用はW1で1個、W2・W3で各2個。購入表は端末分を含み計24個です。');
  h += small(c.note) + wireMenu();
  h += wireConnections(entries);
  if (fork) {
    h += heading('選択中の3D区間') + small(c.name + '　' + c.spec + '　' + c.mm + ' mm') +
      idsLink(unique(siblings.flatMap((w) => w.routes)).filter((id) => id !== c.name).map((id) => 'wire/' + id));
  }
  if (first.id === 'W13') {
    h += small('各線の見積もりは両端の出口間の経路に予長' + c.extraMm + ' mmを加えた値です。赤と黒を1本ずつ用意し、実物に合わせて仕上げます。');
    h += warn('12 VはPD1の入力専用です。5 A常用は未検証です。模擬負荷でPD契約、Pi端の電圧、W13の電流と接点温度を確認してください。');
  } else {
    h += small('この区間の最長経路 ' + (+c.maxMm.toFixed(2)) + ' mm ＋ 予長 ' + c.extraMm + ' mm。5 mm単位で切り上げ。');
  }
  for (const w of entries) {
    h += heading((entries.length > 1 ? w.id + ' ・ ' : '') + '両端の結線');
    for (const [i, [name, from, to, awg]] of w.ends.entries()) {
      const estimate = c.pinEstimatesMm ? '　見積もり ' + c.pinEstimatesMm[i].toFixed(1) + ' mm' : '';
      h += `<div class="wires"><b>${esc(name)}</b>${w.markers ? ' ・ 両端に ' + esc(w.markers[i]) : ''} ・ ${esc(wireGauge(awg))}${w.stock.length ? ' ・ ' + wireStockName(w.stock[i]) : ''}<br>${esc(from)} → ${esc(to)}${estimate}</div>`;
    }
  }
  const page = first.page;
  h += `<div class="files">${local('docs/main/wiring.pdf#page=' + page, '電装図 ' + page, 'external', 'control')}${c.files.map(fileButton).join('')}</div>`;
  if (first.id === 'W13') h += relatedTables(['W13_pins.csv', 'W13_drop.csv', 'W13_trip.csv', 'PD1_bridge.csv', 'PD1_thermal.csv', 'W12_input.csv']);
  h += wireShopLinks(entries) + matchingWires(first);
  if (metadata.length) h += heading('関連する部品') + idsLink(metadata);
  return h + assemblyJump('wire') + refs('wire');
}
function wireCard(w) {
  const source = wireLinks(w)[0];
  const result = `<article class="wireCard" data-harness="${esc(w.id)}">
    <button data-line="wire/${esc(w.id)}" aria-label="${esc(w.id)} の配線詳細と3D">
      <span class="wireName"><b>${esc(w.id)}</b>${esc((w.leg ? legs[w.leg] + '・' : '') + w.title)}</span>
      <span class="wireMeasure">${wireSummary(w)}</span>
      <span class="wireEnds"><span><b>${esc(w.start)}</b> ${esc(w.left)}</span>
        <span><b>${esc(w.end)}</b> ${esc(w.right)}</span></span>
      <span class="wireShow">詳細 ${icon('right')}</span>
    </button>
    <div class="wireShop">${wireMethod(w)}`;
  const ref = held(w) ? '電池側は切断禁止' :
    local(source.url, source.label, 'external');
  return result + `<div>${w.candidate ? `<div class="wireCandidate">${esc(w.candidate)}</div>` : ''}${ref}</div></div></article>`;
}
function wireTotals() {
  const cards = DATA.wiring.totals.map(({awg, pair: can, mm, qty, source}) => {
    const meters = mm / 1000;
    const ref = DATA.wiring.sources[source][0];
    return `<div class="wireAmount"><span>${wireGauge(awg)} ・ ${wireStockName(source)}</span>
      <div><strong>${meters.toFixed(3)} m</strong>${qty}${can ? ' 対（2芯）' : ' 本'}</div>
      ${local(ref.url, ref.label, 'external')}
      <div>${esc(ref.note)}</div></div>`;
  });
  return `<section class="wireStock">
    <h3>線材の見積もり</h3>
    <p>電線1本ごとの長さを合計。CANだけは2芯の撚り対線1組を1対で数えます。端末の予長を含みます。切り損じや販売単位は含みません。</p>
    <p>24 AWGのうちJ9の4～7番とNTC・TSの線を耐熱線として見積もります。各リンクは候補です。実機の温度・屈曲・被覆径に合わせて選び、加工済みの線を使う分は差し引きます。</p>
    <div class="wireAmounts">${cards.join('')}</div>
    <h3>線材と別に扱う配線</h3>
    ${bundles.filter((w) => w.excluded).map((w) =>
      `<div class="wireExcluded">${wireJump(w)}${wireMethod(w)} ${esc(w.candidate || w.note)}</div>`).join('')}
    <h3>共用する端子とハウジング</h3>
    <ul>
      <li>Piの90142-0040は1個。別売の90119-0109はW17とW19に計8個。2・4・6・9番は空き。</li>
      <li>W13は基板上のWAGO端子台とPD1のねじ端子に直接接続します。W12のVHR-2Nは2個、SVH-21T-P1.1は4個。</li>
      <li>W16・W18・W19のSXH-001T-P0.6は4＋7＋4で計15個。XHP-4・7・6は各1個。</li>
      <li>SM4・SM3は各1組。SHFソケットとSYMピンは各7個。STARTとRESETの共通線は1本だけ圧着。</li>
      <li>モーター用XT30(2+2)-Fは接続用20個と端末分4個。上下段の2極XT30UはFとM各4個。</li>
    </ul>
    <p>購入表と基板BOMをまたぐ内訳です。既存の数量に加算しません。</p>
    <div class="files">${['docs/main/purchases.csv', 'electronics/PDB1/bom.csv', 'docs/main/wire_stock.csv', 'docs/main/terminations.csv'].map(fileButton).join('')}</div>
  </section>`;
}

let wireStock = false, shownWires = [];
function renderWiring() {
  pressed($('wireList'), !wireStock);
  pressed($('wireTotal'), wireStock);
  $('wireFilter').hidden = wireStock;
  $('wireIntro').textContent = wireStock
    ? '無通電の仮組み用。実測前の参考値です。'
    : '1本あたりの参考長（予長込み）。W13は仮切り長です。詳細で両端の信号と購入先を確認できます。';
  const tokens = wireQuery.value.trim().split(/\s+/).map(normalize);
  shownWires = bundles.filter((w) => wireStock || ((!wireHow.value || w.how === wireHow.value) &&
    tokens.every((k) => normalize(wireText(w)).includes(k))));
  const count = shownWires.length;
  wireResults.innerHTML = wireStock ? wireTotals() :
    count ? shownWires.map(wireCard).join('') : '<p class="empty">一致する配線がありません。絞り込みを解除するか、W12、CAN、J10などで検索してください。</p>';
  $('wireCount').textContent = wireStock ? '全' + count + '件' : count + ' / ' + bundles.length + ' 件';
  $('wireCSV').disabled = !count;
  $('wireClear').disabled = !wireQuery.value && !wireHow.value;
  wireResults.scrollTop = 0;
}
function openWiring(back = false) {
  if (wireDialog.open) return;
  if (!back || wireStock || !byRoute[sel]?.some((w) => shownWires.includes(w))) wireQuery.value = wireHow.value = '';
  wireStock = false;
  renderWiring();
  wireDialog.showModal();
  if (ready) syncURL();
  if (back && byRoute[sel]) {
    const card = [...wireResults.children].find((el) => byRoute[sel].includes(wireById[el.dataset.harness]));
    if (card) {
      card.classList.add('current');
      card.scrollIntoView({block: 'center'});
    }
  }
}
function saveWires() {
  const rows = [['配線', '用途', '脚', '調達方法', '線材集計', '参考長mm（予長込・W13は仮切り長）', '線種・AWG',
    '信号', '始点', '終点', '始点の処理（配線全体）', '終点の処理（配線全体）', '区間', '電装図ページ',
    '両端の識別表示', 'W13の出口間＋予長の見積もりmm（実物で調整）', '注意', '品番・長さ・条件',
    '候補と確認条件', '線材の参考URL', '材料集計用mm（CANはHに1対分）', '製作ナビ']];
  for (const w of shownWires) {
    const sources = wireLinks(w).map((r) => r.kind + ' ' + r.label + ' ' + r.url + ' ' + r.note).join('\n');
    const link = 'https://neka-nat.github.io/tokoguma/index.html#view=routes&part=' + byLine['wire/' + w.id][0].id;
    for (const [i, [name, from, to, awg]] of w.ends.entries()) {
      const stockLink = w.stock.length ? DATA.wiring.sources[w.stock[i]][0].url : '';
      const amount = w.excluded || name === 'CAN_L' ? 0 : w.mm;
      rows.push([w.id, w.title, w.leg, w.how, stockUse(w, i), w.mm, awg, name, from, to,
        w.left, w.right, wireCodes(w), w.page, w.markers?.[i] || '', routePart(w.id).pinEstimatesMm?.[i] ?? '',
        w.note, w.candidate, sources, stockLink, amount, link]);
    }
  }
  const quote = (s) => '"' + String(s).replaceAll('"', '""') + '"';
  const csv = rows.map((r) => r.map(quote).join(',')).join('\r\n');
  saveFile('\uFEFF' + csv + '\r\n', shownWires.length === bundles.length ? 'tokoguma-wiring.csv' : 'tokoguma-wiring-filtered.csv');
}
for (const value of unique(bundles.map((w) => w.how))) wireHow.add(new Option(value, value));
wireQuery.oninput = wireHow.onchange = renderWiring;
wireQuery.onkeydown = (e) => {
  if (e.key === 'Enter' && !e.isComposing) {
    // A dialog close returns focus to its opener. Do not activate that button again.
    e.preventDefault();
    wireResults.querySelector('button[data-line]')?.click();
  }
};
$('wireCSV').onclick = saveWires;
$('wireClear').onclick = () => {
  wireQuery.value = wireHow.value = '';
  renderWiring();
  wireQuery.focus();
};
$('wireList').onclick = $('wireTotal').onclick = (e) => {
  wireStock = e.currentTarget.id === 'wireTotal';
  renderWiring();
};
$('closeWiring').onclick = () => wireDialog.close();
wireDialog.addEventListener('close', () => {
  if (!wireDialog.open && new URLSearchParams(location.hash.slice(1)).get('panel') === 'wiring') syncURL();
});
