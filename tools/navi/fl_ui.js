const glyphs = {
  back: 'M20 12H4m6-6-6 6 6 6',
  right: 'm9 6 6 6-6 6',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  down: 'M12 4v16m-6-6 6 6 6-6',
  plus: 'M12 4v16M4 12h16',
  minus: 'M4 12h16',
  fit: 'M3 9V3h6M15 3h6v6M3 15v6h6M21 15v6h-6',
  paper: 'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h6',
  folder: 'M3 6h7l2 2h9v12H3zM3 11h18',
  warn: 'M11 3q1-1.6 2 0l9 16q1 2-1 2H3q-2 0-1-2zM12 9v5m0 3v.1',
  done: 'm5 12 4.5 5L20 6',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.1',
  cube: 'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
  turn: 'M5 6 2 10l5 1M3 10c3-6 17-5 18 1 1 4-7 8-14 6m3-3-4 3 3 4',
  zoom: 'M20 20l-4-4a8 8 0 1 0-1 1M10 7v6m-3-3h6',
  save: 'M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5',
  open: 'M13 3h8v8M21 3 9 15M9 5H3v16h16v-6',
  x: 'M5 5l14 14M5 19 19 5',
  search: 'M21 21l-5.4-5.4M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
  ruler: 'M2 17 17 2l5 5L7 22zM6 13l2 2m2-6 3 3m1-7 2 2',
  start: 'M4 20h16M7 20V4h10l-2 4 2 4H7',
  cart: 'M2 4h3l3 12h11l3-9H6M10 20h.1m7 0h.1',
  plate: 'M2 9l10-6 10 6-10 6zM2 14l10 6 10-6',
  print: 'M7 9V3h10v6M7 17H3V9h18v8h-4M7 14h10v7H7zM6 12h1',
  cut: 'M4 19 17 6l3 3L7 22H4v-3ZM4 4h6m-6 0v6m8-6h7m-4 0v4',
  bolt: 'M5 3h14v5H5zM9 8v11l3 3 3-3V8M9 13l6-2m-6 6 6-2',
};
const ico = (k) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${glyphs[k] || glyphs.cube}"></path></svg>`;
const hit = (d, label, cls = 'plain outlined', icon = '') =>
  `<button type="button" class="${cls}" ${d}>${icon ? ico(icon) : ''}${label}</button>`;
const frag = (k, txt, icon = 'paper', cls = 'plain outlined') =>
  `<a class="${cls}" href="${esc(k)}" target="_blank" rel="noopener noreferrer">${ico(icon)}${esc(txt)}</a>`;
const file = (k, title = '', cls = 'plain outlined') => {
  const path = D.links[k],
    name = path.split('/').pop(),
    short = title || name;
  return `<a class="${cls}" href="${esc(path)}" data-file="${esc(k)}" download="${esc(name)}">${ico('save')}${esc(short)}</a>`;
};
const pdf = (key, n, label) => frag(D.links[key] + (n ? '#page=' + n : ''), label);
const checkLink = (key) =>
  hit(`data-go="inspect" data-sub="${key}"`, '検査 ' + key, 'plain outlined', 'ruler');
const partBtn = (id, label = '', cls = 'partLink') =>
  hit(`data-item="${esc(id)}"`, esc(label || parts.get(id)?.title), cls, 'cube');
const boxNote = (s, accent = false) => `<p class="note${accent ? ' caution' : ''}">${esc(s)}</p>`;
const aux = (s) => `<p class="subtle">${esc(s)}</p>`;
const kicker = (tag, title) => `<div class="kicker">${esc(tag)}</div><h1>${esc(title)}</h1>`;
const filesRow = (...items) => `<div class="actions">${items.join('')}</div>`;
const selectOn = (el, v) => el.setAttribute('aria-pressed', v ? 'true' : 'false');
const fmtTime = (t) => (t < 60 ? t + '分' : Math.floor(t / 60) + '時間' + numbered(t % 60) + '分');
const mass = (r) => r.reduce((a, t) => a + Math.round(t.job.g_each * 100), 0) / 100;
const minutes = (r) => r.reduce((a, t) => a + t.job.minutes_each, 0);
const fmtQ = (q, r) => q + ' ' + r.unit;
const row = (k, v) => `<div class="pair"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
const sectionTitle = (t, small = '') =>
  `<h2>${esc(t)}${small ? '<small>' + esc(small) + '</small>' : ''}</h2>`;
const priceTag = (route) =>
  `<span class="badge ${route === '販売候補' ? 'normal' : 'pending'}">${esc(route)}</span>`;
const output = (v, u = '') => `<strong>${esc(v)}<small>${esc(u)}</small></strong>`;
function tick(id, title, detail = '') {
  return `<label class="tick" data-mark="${id}"><input type="checkbox" data-tick="${id}" ${state.done[id] ? 'checked' : ''}><span>${esc(title)}${detail ? '<small>' + esc(detail) + '</small>' : ''}</span></label>`;
}
function renderRail() {
  const heads = { 0: '作業の準備', 2: '造形・加工', 5: '組立', 10: '検査・記録' };
  return seq
    .map(([k, label, ic], i) => {
      const [n, t] = progress(k);
      return (
        (heads[i] ? `<h3>${heads[i]}</h3>` : '') +
        `<button type="button" data-go="${k}" ${state.page === k ? 'aria-current="step"' : ''}><span class="bullet ${t && n === t ? 'filled' : ''}">${t && n === t ? ico('done') : groups.has(k) ? numbered(groups.get(k).number) : ico(ic)}</span><span>${esc(label)}</span><small>${t ? n + '/' + t : ico('right')}</small></button>`
      );
    })
    .join('');
}
function starter() {
  const runs = D.print;
  return (
    kicker('作業の準備　/　FL', '左前脚を1本作る') +
    `<p>機体が進む向きで左前です。内ヨークと下腿はどちらも<b> L </b>を使います。まず試験片で確かめてから、脚を1本だけ仮組みします。</p>
 <div class="estimates"><div>${output(D.stock.length, '品目')}<span>購入・試験用を含む</span></div>
 <div>${output(mass(runs).toFixed(2), 'g')}<span>PETG・試験片込み</span></div>
 <div>${output(Math.floor(minutes(runs) / 60), '時間' + numbered(minutes(runs) % 60) + '分')}<span>6面の造形見積もり</span></div></div>
 ${boxNote('電源はつなぎません。外力でモーターが回ると発電することがあります。脚を支え、指の挟み込みに注意してください。', true)}
 ${sectionTitle('始める前に', 'チェックは作業の記録用')}
 ${preliminary.map((v) => tick(...v)).join('')}
 ${sectionTitle('手元に置く資料')}
 ${filesRow(pdf('leg-assembly', 1, '組立図 7枚'), pdf('paper', 1, '記入用の作業票'), file('project', 'A1 mini 6面'))}
 ${aux('脚単体の範囲は組立図2〜6ページです。7ページの胴体取付と配線は別工程です。')}
 <details class="fold"><summary>追加の部材と作業上の注意</summary><p>胴体へ取り付ける時は別にM01を1個、M3×16と外径6 t0.5の座金を各4個、M4×16と外径8 t0.8の座金を各6個、Ø4×10のピン3本を使います。左前脚分は機体1台の数量に含まれます。</p>
 <p>給電履歴のある機器は残留電圧・熱・残る力にも注意。亀裂、反り、浮き、底付きがあれば作業を止めます。荷重、発熱、歩行性能は未検証です。</p>
 ${filesRow(file('bill', '内訳CSV'), frag('guide.html#guide-safety', '安全上の注意'), pdf('leg-assembly', 7, '取付図'))}</details>`
  );
}
let filterText = '',
  onlyMissing = false,
  onlyReview = false;
function stockPage() {
  return (
    kicker('作業の準備　/　購入リスト', '部材をそろえる') +
    `<p>必要数は左前脚1本と試験・治具の分です。手元数を入力すると不足分と、選んだ販売単位での必要パック数を計算します。</p>
 ${filesRow(hit('data-act="shortage"', '不足分 CSV', 'plain outlined', 'save'), hit('data-act="stock-csv"', '全件 CSV', 'plain outlined', 'save'))}
 ${boxNote('リンクは購入候補です。注文前に型式・公差・入数・在庫を照合してください。機体用と試験用のインサートは分けて用意します。')}
 <div class="filters">
 <label class="search">${ico('search')}<input id="stockSearch" type="search" placeholder="部品名、型番、注文コード" value="${esc(filterText)}" aria-label="購入品の検索"></label>
 <div class="filterRow"><button id="filterMissing" data-act="missing" aria-pressed="${onlyMissing}">不足のみ</button><button data-act="review" id="filterReview" aria-pressed="${onlyReview}">要照合・指定・資料</button><small id="stockStats" role="status"></small></div></div>
 <div id="orderList">${stockResults()}</div>
 <details class="fold"><summary>今回の数量に含まれないもの</summary><p>胴体取付用のHAA出力側締結具、配線、工具、予備は別枠です。J03の圧入試験を繰り返す場合はインサートをその分追加してください。機体全体へ進む際は使用できる現物の数を差し引きます。</p>${filesRow(file('bill', '設計表との対応'), file('buy-bom', '機体全体の購入表'))}</details>`
  );
}
function lack(r) {
  return Math.max(0, need(r) - state.buy[r.id]);
}
function quantityInfo(r) {
  const remaining = lack(r);
  return `<b class="${remaining ? 'warm' : 'cold'}">${remaining ? '不足 ' + fmtQ(remaining, r) : '数量あり'}</b>${r.pack > 1 && remaining ? ' ・ ' + Math.ceil(remaining / r.pack) + 'パック分' : ''}`;
}
function stockInfo(r, withCount = true) {
  const n = state.buy[r.id],
    a = need(r);
  const pack = r.pack === 0 ? '販売単位を確認' : r.pack > 1 ? '入数例 ' + r.pack + r.unit : '単品';
  return `<div class="supply" data-supply="${r.id}"><div class="sname"><b>${esc(r.name)}</b>${priceTag(r.route)}</div>
   <div class="usage">${esc(r.usage)} ・ 本体 ${r.qty + r.unit}${r.extra ? ' ＋ 別枠 ' + r.extra + r.unit : ''}</div>
   <div class="orderLink">${frag(r.url, r.supplier + '　' + r.code, 'open', 'vendor')}<span>${pack}</span></div>
   ${r.contact ? frag(r.contact, 'NOKの製品窓口', 'open', 'vendor') : ''}
   ${r.reference ? frag(r.reference, '日本ドライブイットの下穴寸法表', 'open', 'vendor') : ''}
   <p class="subtle">${esc(r.note)}</p>
   ${
     withCount
       ? `<div class="orderInput"><span>必要 <b>${a + r.unit}</b></span><label>手元<input type="number" inputmode="numeric" min="0" max="99999" step="1" data-count="${r.id}" aria-label="${esc(r.name)}の手元数" value="${n || ''}" placeholder="0"></label><span class="lack" aria-live="polite">${quantityInfo(r)}</span>
   <button class="plain outlined quick" type="button" data-fill="${r.id}" aria-label="${esc(r.name)}の必要数を入力">必要数</button></div>`
       : ''
   }
   <div class="chips">${r.picks.map((k) => partBtn(k)).join('')}</div></div>`;
}
function matchesStock(r) {
  return (
    (!onlyMissing || lack(r) > 0) &&
    (!onlyReview || r.route !== '販売候補') &&
    normalize(
      [r.name, r.id, r.group, r.usage, r.supplier, r.code, r.note, ...Object.keys(r.source)].join(' '),
    ).includes(normalize(filterText))
  );
}
function stockResults() {
  const visible = D.stock.filter(matchesStock);
  if (!visible.length)
    return `<div class="empty">該当する品目はありません。${hit('data-act="showAll"', 'すべて表示')}</div>`;
  let g = '';
  return visible
    .map((v) => {
      const header = g === v.group ? '' : sectionTitle(v.group);
      g = v.group;
      return header + stockInfo(v);
    })
    .join('');
}
function fileParts(p) {
  return filesRow(
    ...p.files.map((f) => file(f, f === 'holes' ? '加工穴表' : f.split('.').at(-1).toUpperCase())),
  );
}
function makeSwitch(items, ic) {
  return `<div class="tiles">${items.map((v) => `<button type="button" data-go="${state.page}" data-sub="${v.id}" aria-pressed="${state.sub === v.id}"><span class="tile-id">${state.done[v.id] ? ico('done') : ic === 'bed' ? numbered(v.job.plate) : v.id}</span>${esc(ic === 'bed' ? v.title.replace('の試験片', '') : v.title.replace('クランク', '').replace('外ヨークの', '').replace('HFEの', '').replace('ロッドの', ''))}</button>`).join('')}</div>`;
}
function printPage(test) {
  const el = prints.get(state.sub),
    r = el.job,
    ls = test ? D.print.slice(0, 2) : D.print.slice(2);
  return (
    kicker('A1 mini　/　' + (test ? '01・02' : '03〜06'), test ? '試験片を作る' : '脚を造形する') +
    (test
      ? ''
      : progress('trial')[0] < 4
        ? boxNote('試験片の確認が残っています。03〜06の造形前に01・02の結果と相手部品を確認します。', true)
        : '') +
    `<p>${test ? '天井とはめ合いを同じ条件で先に試します。' : '左前脚用の4点を1個ずつ造形します。'}計 ${mass(ls).toFixed(2)} g、${fmtTime(minutes(ls))}の見積もりです。</p>
    ${file('project', 'A1 mini用 3MF（01〜06）', 'largeFile')}
    ${aux('Bambu Studioでプロジェクトとして開き、対象面を選んでスライスします。G-codeは含みません。')}
    ${makeSwitch(ls, 'bed')}
    <div class="specHead"><img src="${esc(el.thumb)}" alt="${esc(el.title)}のプレート上の配置"><div><small>プレート ${numbered(r.plate)}　/　${esc(el.id)}</small><h2>${esc(el.title)}</h2><span>${r.g_each.toFixed(2)} g　・　${fmtTime(r.minutes_each)}　・　1個</span></div></div>
    ${row('造形時の外形', el.dims.join(' × ') + ' mm')}
    ${row('外周 / 支持材', r.walls + '周 / ' + (r.support_on_bed ? 'プレートからのみ' : 'なし'))}
    ${row('初層の最小余白', r.first_layer_edge_mm + ' mm')}
    ${boxNote(el.notes, el.id === 'thigh')}
    ${['J03', 'shank_L'].includes(el.id) ? insertHelp() : ''}
    ${fileParts(el)}
    ${tick(el.id, '造形して、ブリムと支持材を除去した')}
 ${test ? tick(...firstRun[el.id === 'J04' ? 0 : 1]) + filesRow(checkLink('M01')) : filesRow(...(el.id === 'shank_L' ? [pdf('fit', 7, '原寸図 7')] : []), hit('data-act="installed"', '取り付け位置', 'plain outlined', 'cube'))}
 ${el.id === 'J03' ? sectionTitle('はめ合いに使う現物') + filesRow(goBuild('M01'), goBuild('M03')) + filesRow(...['608', 'axle', 'm3i', 'm6i'].map((k) => hit('data-stock-detail="' + k + '"', esc(supplies.get(k).name), 'plain outlined', 'cart'))) + aux('圧入したインサートは試験用です。残りは損傷や変形がないか確認します。') : ''}
    <details class="fold"><summary>造形条件とスライス結果</summary><p>0.4 mmノズル、テクスチャードPEI、Generic PETG、積層0.20 mm、ジャイロイド35%、上下各5層、外側ブリム3 mm。自動回転と縮小は避け、実際のノズル・材料とプレビューを確認してください。</p>
    <p>${esc(D.studio)}での6面版の見積もりです。乾燥・準備・交換・失敗は含みません。材料や方向を変えたら試験片から確認してください。</p>
    ${filesRow(file('print-list', '6面 CSV'), frag('guide.html#guide-printing', '造形ガイド'))}</details>`
  );
}
function metalPage() {
  const m = metals.get(state.sub),
    items = D.holes.filter((v) => v.part === m.id);
  return (
    kicker('加工の準備　/　各1点', '金属部品と治具') +
    `<p>左前脚の金属部品4点と治具J02を用意します。公差、下穴径、リーマ代、仕上げと工具逃げを加工先と決めます。</p>
 ${makeSwitch(D.metal, 'metal')}
 <div class="specHead"><span class="blockID">${m.id}</span><div><small>${esc(m.material)}　/　1${m.id === 'M04' ? '枚' : '個'}</small><h2>${esc(m.title)}</h2></div></div>
 <p>${esc(m.notes)}</p>${row('参考外形（X × Y × Z）', m.dims.join(' × ') + ' mm')}${fileParts(m)}
 ${['M01', 'M03'].includes(m.id) ? filesRow(goBuild('J03'), checkLink(m.id === 'M01' ? 'M03' : 'M05')) : ''}
 ${['M02', 'M04'].includes(m.id) ? filesRow(checkLink('M02'), ...(m.id === 'M02' ? [checkLink('M04')] : [])) : ''}
 ${m.fit ? filesRow(pdf('fit', m.fit, '原寸図 ' + m.fit)) : ''}
 ${m.id === 'J02' ? filesRow(hit('data-go="stock" data-sub="jpin"', '別手配のピン2本'), checkLink('M05')) : ''}
 ${boxNote('原寸図は照合用です。実寸で印刷し、縦横100 mmの目盛りを確認。加工にはSTEP・DXFと決定した公差を使用します。', true)}
 ${items.length ? `<details class="fold"><summary>加工穴 ${items.length}か所</summary><p>座標は単品STEPと共通。Yは加工面から反対面へ。タップのCAD形状はねじ外径相当です。</p><table class="holes"><thead><tr><th>仕上げ</th><th>X</th><th>Z</th><th>Y 始 → 終</th></tr></thead><tbody>${items.map((q) => `<tr><td>${esc(q.finish)}</td><td>${+Number(q.x_mm).toFixed(3)}</td><td>${+Number(q.z_mm).toFixed(3)}</td><td>${+q.from_y_mm} → ${+q.to_y_mm}</td></tr>`).join('')}</tbody></table>${aux('単位mm。画面では座標を小数3桁まで表示。加工穴表の原値を照合してください。')}</details>` : ''}
 ${tick(m.id, m.id === 'J02' ? 'ピンの実径・直角と芯間を測った' : '現物の寸法と相手部品を照合した')}
 ${filesRow(file('metal-list', '加工リスト'), frag('guide.html#guide-parts', '部品ガイド'))}`
  );
}
function chapterPage() {
  const g = groups.get(state.page),
    t = taskBy.get(state.sub),
    n = g.tasks.indexOf(t);
  const lines = Object.entries(t.uses);
  return (
    kicker('組立 ' + numbered(g.number) + ' / 05　・　脚の組立図 ' + (g.number + 1) + 'ページ', g.title) +
    `<div class="taskIndex">${g.tasks.map((item, i) => `<button data-go="${g.id}" data-sub="${item.id}" type="button" aria-pressed="${item.id === t.id}"><b>${state.done[item.id] ? ico('done') : numbered(i + 1)}</b><span>${esc(item.title)}</span></button>`).join('')}</div>
 <section class="currentTask"><small>作業 ${n + 1} / 3</small><h2>${esc(t.title)}</h2><p>${esc(t.text)}</p></section>
 ${g.id === 'rod' && n === 0 ? `<div class="unitPair"><span>全ねじ<b>140 mm</b></span>${ico('arrow')}<span>球の芯間<b>180 mm</b></span></div>${filesRow(hit('data-go="metal" data-sub="J02"', 'J02治具を見る', 'plain outlined', 'cube'), checkLink('M05'))}` : ''}
 ${g.id === 'knee' ? `<button class="stack" data-act="stack"><img alt="膝軸の積層とロッド取付部。拡大して見る" src="${D.links.stack}"></button>` : ''}
 ${sectionTitle('この作業で使う部品', '3Dで位置を確認')}
 <div class="chips">${t.group.map((k) => partBtn(k)).join('')}</div>
 ${lines.length ? `<div class="used">${lines.map(([k, q]) => `<button data-stock-detail="${k}"><span>${esc(supplies.get(k).name)}</span><b>${q + supplies.get(k).unit}</b>${ico('right')}</button>`).join('')}</div>` : ''}
 ${boxNote(g.warning, true)}
 ${tick(t.id, 'この作業を終えた', '検査の記入は別に行います。')}
 ${filesRow(hit('data-act="diagram"', '組立図を拡大', 'plain outlined', 'fit'), pdf('leg-assembly', g.number + 1, 'PDF ' + (g.number + 1) + 'ページ'), ...g.checks.map(checkLink))}
 <details class="fold"><summary>原文と寸法の照合</summary>${g.source.map((t) => '<p>' + esc(t) + '</p>').join('')}${filesRow(pdf('fit', g.fit, { 6: 'RS02出力面・M02', 7: '下腿・M03', 8: '外ヨーク・M04' }[g.fit] + ' 図' + g.fit), ...(g.id === 'outer' ? [pdf('fit', 8, '外ヨーク・M04 図8')] : []), frag('guide.html#task-' + g.id, '組立ガイド'))}
 ${aux('原寸図はA4実寸、縦横100 mmの目盛りで確認。6ページ下段は8倍。')}</details>`
  );
}
