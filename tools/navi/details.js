const units = (k, n = C[k].qty) => n + ' ' + C[k].unit;
const heading = (name) => `<h3>${esc(name)}</h3>`;
const small = (msg) => `<p class="fine">${esc(msg)}</p>`;
const note = (msg) => `<p class="note">${esc(msg)}</p>`;
const warn = (msg) => `<div class="notice">${esc(msg)}</div>`;
function row(label, val, cls = '') {
  return `<div class="row"><span>${esc(label)}</span><strong class="${cls}">${esc(val)}</strong></div>`;
}
function local(url, text, ico = '', style = '') {
  return `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="${style}">${esc(text)}${ico ? icon(ico) : ''}</a>`;
}
function boardPage(board, ref = '') {
  const path = C[board].files.find((p) => p.endsWith('-assembly.html'));
  return path + '#navi=1' + (ref ? '&ref=' + encodeURIComponent(ref) : '');
}
function fileButton(path) {
  const name = path.split('/').pop(),
    ext = name.split('.').pop();
  const names = {
    'wiring.pdf': '電装図',
    'machining.csv': '加工穴表',
    'frame_slots.csv': '溝ナット配置',
    'wire_stock.csv': '材料取り',
    'terminations.csv': '端子表',
    'bom.csv': '基板BOM',
    'PWR1.pdf': '回路図',
    'PDB1.pdf': '回路図',
    'tokoguma-a1-mini.3mf': '13面 3MF',
    'parts.csv': '製作部品表',
    'purchases.csv': '購入表',
    'catalog.json': '部品・組立カタログ JSON',
    'placements.json': '3D配置表 JSON',
  };
  const label =
    names[name] ||
    (name.endsWith('assembly.html')
      ? '実装照合図'
      : (name.startsWith('J02') ? 'J02 ' : '') + ext.toUpperCase());
  if (name.endsWith('-assembly.html')) {
    const board = name.split('-')[0],
      ref = C[sel].board === board ? C[sel].name : '';
    return local(boardPage(board, ref), ref ? ref + ' の実装図' : label, 'external', 'control');
  }
  if (['html', 'pdf'].includes(ext)) return local(path, label, 'external', 'control');
  return `<a class="control" href="${esc(path)}" download="${esc(name)}">${esc(label)}${icon('download')}</a>`;
}
function related(k) {
  const matches = byLine[k] || [];
  if (matches.length < 2) return '';
  const where = (o) => {
    const id = o.id.split('/').slice(1).join('/');
    if (legs[o.scope]) {
      const mark =
        byLine[k].filter((p) => p.scope === o.scope).length === 1
          ? ''
          : id.startsWith('M_')
            ? ' ' + id.slice(2)
            : id.includes('PHS6_')
              ? ' ' + id.slice(-1)
              : ' ' + id;
      return o.scope + mark;
    }
    if (o.id.startsWith('frame/') && o.id.includes('_HAA_')) return o.loc.split('・')[0] + ' HAA';
    if (k === 'hfs' || k === 'body_half') return o.title.split('・')[1];
    if (o.lines.includes('button')) return o.title;
    return id;
  };
  return (
    heading('機体上の配置') +
    `<div class="along">${matches.map((o) => `<button data-place="${esc(o.id)}" aria-pressed="${o === active}" aria-label="${esc(o.loc + ' ' + o.id)}">${esc(where(o))}</button>`).join('')}</div>`
  );
}
function urls(c) {
  const stock = legs[active?.scope] ? stockFor(c) : [];
  const links = stock.map((item) => {
    const pack = item.pack ? item.pack + item.unit + '入り' : '入数要確認';
    const code = item.supplier + ' · ' + item.code;
    return [item.route + '　' + code, item.name + '　' + pack, item.url, item.note];
  });
  for (const link of c.urls || []) {
    if (!links.some((row) => row[2] === link[2])) links.push(link);
  }
  if (!links.length) return '';
  return (
    heading('購入先・資料') +
    links
      .map(
        ([type, vendor, url, explain]) =>
          `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="shop"><div><span>${esc(type)}</span>${esc(vendor)}</div>${icon('external')}</a><div class="fine">${esc(explain)}</div>`,
      )
      .join('')
  );
}
function assemblyJump(k) {
  const more = (active?.stepIds || []).filter((id) => id !== k);
  const links = more.length
    ? '<div class="along">' + more.map((id) => '<button data-step="' + esc(id) + '">' + esc(G[id].title) + icon('right') + '</button>').join('') + '</div>'
    : '';
  return `<button class="cta" data-step="${k}"><span>${G[k].number ? '組立手順を見る' : '配線の照合方法'} </span>${icon('arrow')}</button>` + links;
}
function relatedTables(keys) {
  const r = outIndex.filter((x) => keys.includes(x.path.split('/').at(-1)) && x.group === '計算');
  return (
    heading('関連する試算') +
    `<div class="along">${r.map((x) => `<button data-calc="${outIndex.indexOf(x)}">${esc(x.title)}${icon('right')}</button>`).join('')}</div>`
  );
}
function idsLink(keys) {
  return `<div class="along">${keys.map((k) => `<button data-line="${esc(k)}">${esc(C[k].name)}${icon('right')}</button>`).join('')}</div>`;
}
function detailsHTML() {
  const o = active,
    c = C[sel],
    kind = o?.kind || c.kind,
    isRef = kind === 'datum',
    isSet = kind === 'set';
  const title =
    isRef || isSet
      ? o.title
      : c.kind === 'component'
        ? c.board + ' / ' + c.name
        : c.kind === 'route'
          ? c.name
          : o?.title || c.name;
  const panel = isSet && o.lines.includes('button');
  const badge = panel ? '押ボタン一式' : display[kind];
  let html = `<div class="eyebrow"><span class="kind ${kind}">${badge}</span><span>${esc(o?.loc || '部品表から参照')}</span></div>
   <h2>${esc(title)}</h2><div class="partCode">${esc(c.kind === 'component' ? c.mpn : o ? o.id : sel)}</div>`;
  if (isRef) {
    html +=
      note('取付位置や必要な空間を表す参考形状です。購入数量には加えません。') +
      heading('関連部品') +
      idsLink([sel]) +
      assemblyJump(guideId);
    return html;
  }
  if (!o) html += note('独立した3D形状はありません。機体の購入表に含まれる項目です。');
  if (isSet) {
    if (panel) {
      const reset = o.lines.includes('reset');
      html +=
        warn('代替候補・実機未確認。無通電で押したときだけ2（COM）と1（NO）が導通することを確認し、3は絶縁します。') +
        row('W18 共通線', 'SM3.1 → 2（COM）') +
        row('W18 信号線', (reset ? 'SM3.2 ARM_N' : 'SM3.3 START_N') + ' → 1（NO）') +
        '<div class="refBlock">' +
        local('guide.html#panel-switches', '取付穴と接点の条件', 'external') +
        local('docs/main/fit.pdf#page=5', '上蓋の原寸図', 'external') +
        local('docs/main/wiring.pdf#page=4', '電装図 4', 'external') +
        '</div>' +
        idsLink([reset ? 'wire/W18_reset' : 'wire/W18_start', 'PWR1/J9', 'guard']) +
        (byLine[sel].length > 1 ? related(sel) : idsLink([reset ? 'start' : 'reset']));
    }
    html += small('この位置で使う部品と、機体1台分の合計を示します。');
    const lines = panel ? [sel, ...o.lines.filter((k) => k !== sel)] : o.lines;
    for (const k of lines) {
      const v = C[k];
      html += `<div class="kit"><h3>${esc(v.name)}</h3><span class="partCode">${esc(k)}</span><p>${esc(v.spec)}</p>${row('この位置', units(k, o.quantities[k]), 'qty') + row('1台分', units(k), 'qty')}${note(v.note)}${urls(v)}</div>`;
    }
    return html + assemblyJump(guideId) + refs(guideId);
  }
  if (c.kind === 'route') {
    html +=
      `<p class="spec">${esc(c.spec)}</p>` +
      row('仮の材料長', c.mm + ' mm', 'qty') +
      row('線種・AWG', c.awg) +
      note(c.note) +
      heading('端子ごとの結線') +
      c.ends
        .map(
          ([name, from, to, awg]) =>
            `<div class="wires"><b>${esc(name)}</b> ・ ${esc(awg)}<br>${esc(from)} → ${esc(to)}</div>`,
        )
        .join('');
    html += `<div class="files">${c.files.map(fileButton).join('')}${fileButton('docs/main/wiring.pdf')}</div>`;
    const links = {
      W14_USB: ['W14', 'Pi', 'Hub'],
      W10_in: ['W10', 'W10_crimp', 'W10_seal'],
      W10_pack: ['pack', 'W10'],
      W11: ['W11', 'lug'],
      W12: ['W12_aux', 'PWR1/J7', 'PDB1/J1'],
      W13: ['Pi', 'W19', 'gpio_crimp', 'PDB1/J2'],
      W16: ['PWR1/J8', 'XH', 'stop_link'],
      W16_stop: ['stop', 'stop_link'],
      W17_IMU: ['Pi', 'IMU', 'W19', 'gpio_crimp'],
      W18: ['PWR1/J9', 'XH', 'panel_link', 'reset', 'start', 'hot_ntc', 'TS'],
      W18_ntc: ['hot_ntc'],
      W18_start: ['start'],
      W18_reset: ['reset'],
      W19: ['PWR1/J10', 'W19', 'gpio_crimp', 'Pi'],
    };
    const wires =
      links[c.name] ||
      (/^TS_/.test(c.name)
        ? ['TS']
        : /^RD\d/.test(c.name)
          ? ['RD', 'lug']
          : /^feed_/.test(c.name)
            ? ['feed_link']
            : /^W1C_/.test(c.name)
              ? ['Hub', 'can_end']
              : /^W/.test(c.name)
                ? ['branch', 'XT']
                : []);
    if (wires.length) html += heading('関連する部品') + idsLink(wires);
    return html + assemblyJump('wire') + refs('wire');
  }
  if (c.kind === 'component') {
    const side = c.side === 'Top' ? '表面' : '裏面';
    html +=
      `<p class="spec">${esc(c.spec)}</p>` +
      row('実装面', side + ' ・ ' + c.mount) +
      (c.value !== c.mpn ? row('回路図の値', c.value) : '') +
      row('フットプリント', c.package, 'value') +
      row('同一品番 / 基板1枚', c.qty + ' 個', 'qty') +
      row('部品番号', c.refs.join(' · '), 'value') +
      row('JLCPCB', c.jlc || '番号未確定', 'value');
    if (c.status === 'Check') html += warn('実装品番の照合待ちです。未実装の指定ではありません。');
    if (sel === 'PWR1/D2')
      html += note('単方向の保護部品。指定品の入手と実装は未確認です。末尾の -L も照合します。');
    if (sel === 'PWR1/U5') html += note('チューブ品。実装設備への適合は未確認です。');
    if (sel === 'PWR1/J9')
      html += heading('W18 の操作部') + idsLink(['reset', 'start', 'wire/W18', 'panel_link']);
    html += small('基板一式の内訳です。機体の購入数には加算しません。3Dは取付確認用の外形です。');
    html += `<div class="files">${C[c.board].files.map(fileButton).join('')}</div>`;
    if (c.refs.length > 1)
      html += heading('同じ型番の実装箇所') + idsLink(c.refs.map((ref) => c.board + '/' + ref));
    html += urls(c) + assemblyJump(guideId) + refs(guideId);
    return html;
  }
  if (c.kind === 'board') {
    const n = parts.filter((k) => C[k].board === sel),
      un = n.filter((k) => C[k].status === 'Check');
    html +=
      `<p>${esc(c.spec)}</p>` +
      row('1台分', units(sel), 'qty') +
      row('実装点数', n.length + ' 点') +
      row('品番の照合待ち', un.length + ' 点');
    html += small('基板とその上の部品は別の階層です。内訳から記号を選択できます。');
    html += `<div class="files">${c.files.map(fileButton).join('')}</div>`;
    html += heading('品番の照合が必要な部品') + idsLink(un);
    if (sel === 'PWR1') html += heading('梱包形態を確認') + idsLink(['PWR1/U5']);
    html += relatedTables(
      sel === 'PWR1'
        ? ['precharge.csv', 'input_limits.csv', 'fuses.csv']
        : ['pdb1_thresholds.csv', 'pdb1_traces.csv', 'regen.csv'],
    );
    return (
      html +
      warn('試作設計です。部品の確保と実装の受入は未確認です。') +
      assemblyJump(guideId) +
      refs(guideId)
    );
  }
  const manufactured = ['cut', 'print'].includes(c.kind);
  html += `<p class="spec">${esc(c.spec)}</p>`;
  if (sel === 'pack' || sel === 'charger')
    html +=
      warn('選定中です。発注と通電は保留し、取付確認にはダミーを使います。') +
      local('guide.html#guide-battery', '電池の適合条件', 'external');
  if (o && legs[o.scope] && (sel.startsWith('shank_') || sel.startsWith('yoke_in_'))) {
    const y = occ.get(o.scope + '/yoke_in').lines[0].slice(-1),
      s = occ.get(o.scope + '/shank').lines[0].slice(-1);
    html += row('この脚の組合せ', o.scope + '　内ヨーク ' + y + ' ／ 下腿 ' + s);
  }
  if (o?.pairedWith) html += note('上下のプラグで1組です。下段の相手側と重複して数えません。');
  if (o && o.quantities[sel] > 1) html += row('この位置', units(sel, o.quantities[sel]));
  if (o && legs[o.scope]) {
    if (sel === 'tie_rod') {
      const count = (id) => legStock.get(id).perLeg[o.scope];
      html += row('この脚', '全ねじ ' + count('stud') + '本 ＋ ナット ' + count('m6n') + '個');
    } else {
      const n = byLine[sel].filter((v) => v.scope === o.scope).reduce((t, v) => t + (v.quantities[sel] || 0), 0);
      if (n > o.quantities[sel]) html += row('この脚', units(sel, n));
    }
  }
  html += row('機体1台分', units(sel), 'qty');
  if (sel === 'tie_rod') html += row('組立後の芯間', '180 mm');
  if (sel === 'hfs' || sel === 'slot5') html += row('先入れナットの位置', '前端から 118 mm');
  if (manufactured) {
    html +=
      row('部品表ID', sel, 'value') +
      row(
        c.kind === 'print' ? '造形姿勢の寸法' : '素材向きの寸法',
        c.dims.map((v) => +v.toFixed(2)).join(' × ') + ' mm',
      );
    if (c.plate) {
      html +=
        row('A1 mini', 'プレート ' + String(c.plate.plate).padStart(2, '0')) +
        row('造形見積 / 個', c.plate.g_each + ' g ・ ' + c.plate.minutes_each + ' 分');
    }
  }
  html += c.note.startsWith('生産終了') ? warn(c.note) : note(c.note);
  const links = manufactured ? '' : urls(c);
  html += links;
  if (c.kind === 'buy' && !links && sel !== 'pack' && sel !== 'charger') {
    html +=
      small('販売リンクは未登録です。') +
      local('guide.html#guide-parts', '調達条件を確認', 'external', 'ref');
  }
  if (c.files?.length) {
    html +=
      heading(sel === 'tie_rod' ? '芯間確認用の治具' : '製作データ') +
      `<div class="files">${c.files.map(fileButton).join('')}${c.plate ? fileButton('out/main/tokoguma-a1-mini.3mf') : ''}</div>`;
  }
  html += assemblyJump(guideId);
  if (o) html += related(sel);
  if (sel === 'tie_rod') html += heading('一緒に使う部品') + idsLink(['rod_end', 'shoulder', 'M02', 'M03']);
  if (sel === 'W19' || sel === 'gpio_crimp')
    html += heading('端子とハウジング') + idsLink([sel === 'W19' ? 'gpio_crimp' : 'W19']);
  const via = {
    W14: ['W14_USB'],
    W10: ['W10_pack', 'W10_in'],
    W10_seal: ['W10_in'],
    W10_crimp: ['W10_in'],
    W11: ['W11'],
    W12_aux: ['W12'],
    IMU: ['W17_IMU'],
    W19: ['W13', 'W17_IMU', 'W19'],
    gpio_crimp: ['W13', 'W17_IMU', 'W19'],
    XH: ['W16', 'W18', 'W19'],
    stop: ['W16', 'W16_stop'],
  };
  if (via[sel]) html += heading('配線経路') + idsLink(via[sel].map((s) => 'wire/' + s));
  const linked = {
    motor: ['drive.csv', 'holding.csv'],
    pack: ['pack_load_line.csv', 'pack_window.csv'],
    RD: ['rd_rms.csv', 'rd_short.csv'],
    spreader: ['plate.csv', 'thermal_budget.csv'],
    W11: ['precharge.csv'],
    TS: ['thermal_loop.csv'],
    hot_ntc: ['ntc.csv'],
  };
  if (linked[sel]) html += relatedTables(linked[sel]);
  if (sel === 'Pi' || sel === 'IMU')
    html += heading('デッキ上の接続') + idsLink([sel === 'Pi' ? 'IMU' : 'Pi', 'W19', 'gpio_crimp', 'Hub']);
  if (sel === 'hfs') html += heading('中央と端面の締結') + idsLink(['slot5', 'join_fix', 'end_fix']);
  if (sel === '608') html += heading('膝軸の積層') + idsLink(['shim05', 'shim10', 'collar', 'axle']);
  if (['thigh', 'yoke_in_L', 'yoke_in_R', 'M01', 'M02'].includes(sel))
    html += heading('同じ脚の駆動部') + idsLink(['motor', 'tie_rod', 'rod_end']);
  html += refs(guideId);
  return html;
}
function refs(k) {
  const g = G[k],
    ch = mode === 'step' ? g.check : C[sel]?.check || g.check;
  const check = DATA.checks[ch];
  const inspection = check ? heading('検査票 ' + ch + '　' + check[0]) + small(check[1]) : '';
  const jump = '#task-' + k;
  const sheet = check ? local('docs/main/inspection.pdf#page=' + check[2], '検査票 ' + ch, 'external') : '';
  return (
    inspection +
    `<div class="refBlock">${local('guide.html' + jump, '手順の原文', 'external')}${sheet}${local('guide.html#guide-safety', '安全上の注意', 'external')}</div>`
  );
}
function stepHTML() {
  const g = G[guideId],
    idx = steps.indexOf(guideId),
    prev = steps[idx - 1],
    next = steps[idx + 1];
  const position = g.number ? '工程 ' + String(g.number).padStart(2, '0') + ' / ' + stepCount : '付録 ・ 配線経路';
  let h = `<div class="chapter"><button aria-label="前の工程" ${prev ? 'data-step="' + prev + '"' : 'disabled'}>${icon('back')}</button><span class="steps">${position}</span><button aria-label="次の工程" ${next ? 'data-step="' + next + '"' : 'disabled'}>${icon('arrow')}</button></div><h2>${esc(g.title)}</h2>`;
  const leg = legOf(active);
  if (leg && g.focusByLeg[leg]) {
    h += '<div class="along">' + Object.entries(legs).map(([id, label]) =>
      '<button data-leg="' + id + '" aria-pressed="' + (id === leg) + '">' + esc(label) + '</button>'
    ).join('') + '</div>';
    h += small('図と原文は左前脚（FL）の例です。ここでは選んだ脚の部品番号を表示します。');
    if (leg && leg !== 'FL') {
      const y = occ.get(leg + '/yoke_in').lines[0],
        s = occ.get(leg + '/shank').lines[0];
      h +=
        warn(
          '表示は' +
            legs[leg] +
            '（' +
            leg +
            '）です。内ヨーク ' +
            y.at(-1) +
            ' と下腿 ' +
            s.at(-1) +
            ' を使います。',
        ) + local('docs/main/leg-assembly.pdf#page=1', '前後・左右の対応図', 'external', 'ref');
    }
  }
  if (g.image)
    h += `<a class="art" href="${esc(g.pdf)}" target="_blank" rel="noopener"><img alt="${esc(g.title)}の図" src="${esc(g.image)}"><span>${g.pdf.includes('leg-assembly') ? '組立図' : '原寸照合図'}　PDF p.${g.pdf.split('=')[1]} を開く${icon('external')}</span></a>`;
  if (guideId === 'spine') h += local('guide.html#trial', '先に試験片で確認する', 'external', 'ref');
  if (guideId === 'wire')
    h += `<div class="files">${[g.pdf, 'docs/main/terminations.csv', 'docs/main/wire_stock.csv'].map(fileButton).join('')}</div>`;
  if (guideId === 'attach') h += warn('電源板とデッキを入れる前に、機体と脚を別々に支持します。');
  if (['tray', 'pdb', 'pwr', 'cover', 'deck'].includes(guideId))
    h += warn('ダミーを使う無通電の仮組みです。取付と干渉の照合に限ります。');
  const grouped = O.filter(
    (o) =>
      o.stepIds.includes(guideId) &&
      o.kind !== 'datum' &&
      !['component', 'route'].includes(o.kind) &&
      (!o.leg || o.leg === chosenLeg),
  );
  const relevant = [...new Set([...(guideId === 'rod' ? ['M02', 'M03'] : []), ...grouped.flatMap((o) => o.lines)])];
  const instruction = (p) => g.focusByLeg[leg]
    ? p.replace(/\b(yoke_in|shank)_[LR]\b/g, (_, localId) => occ.get(leg + '/' + localId).lines[0])
    : p;
  h += `<ol>${g.points.map((p) => `<li>${esc(instruction(p))}</li>`).join('')}</ol>`;
  if (guideId === 'knee') h += local('docs/main/img/stack.svg', '軸受とシムの断面図', 'external', 'ref');
  h += small('要点の抜粋です。寸法・照合条件は原文で確認してください。') + refs(guideId);
  if (relevant.length) h += heading('関連する部品') + idsLink(relevant);
  if (next)
    h += `<button class="cta" data-step="${next}"><span>${next === 'wire' ? '配線の照合へ' : '次へ　' + esc(G[next].title)}</span>${icon('arrow')}</button>`;
  return h;
}
function detail() {
  $('permalink').disabled = false;
  all('[data-detail]').forEach((b) => {
    b.disabled = false;
    pressed(b, b.dataset.detail === mode);
  });
  $info.innerHTML = mode === 'part' ? detailsHTML() : stepHTML();
  if (active?.scope === 'FL') {
    const link = document.createElement('a');
    link.className = 'control bench';
    link.id = 'partBench';
    link.href = 'fl.html#part=' + encodeURIComponent(active.id).replaceAll('%2F', '/');
    link.textContent = '左前脚の製作手順で見る';
    link.innerHTML += icon('arrow');
    const code = $info.querySelector('.partCode');
    if (mode === 'part' && code) code.after(link);
    else $info.prepend(link);
  }
  $info.scrollTop = 0;
}
function resources() {
  const groups = [
    [
      '製作ガイド',
      [
        ['guide.html#guide-about', '概要'],
        ['guide.html#models', 'CAD・基板'],
        ['guide.html#guide-safety', '安全'],
        ['guide.html#guide-parts', '調達'],
        ['guide.html#panel-switches', 'START・RESET'],
        ['guide.html#guide-assembly', '組立'],
        ['guide.html#guide-body', '胴体'],
        ['guide.html#guide-printing', '造形'],
        ['guide.html#guide-battery', '電池'],
        ['guide.html#guide-power', '電源'],
        ['guide.html#guide-simulation', 'シミュレーション'],
        ['guide.html#guide-development', '再生成'],
      ],
    ],
    [
      '図面・検査',
      ['fit', 'inspection', 'leg-assembly', 'wiring'].map((k, i) => [
        'docs/main/' + k + '.pdf',
        ['原寸照合図', '検査票', '脚の組立図', '電装図'][i],
      ]),
    ],
    [
      '基板の実装図',
      [
        [boardPage('PWR1'), 'PWR1'],
        [boardPage('PDB1'), 'PDB1'],
        ['guide.html#pcb-sourcing', '要照合品の説明'],
      ],
    ],
    [
      '組立・造形の補助ツール',
      [
        ['guide.html#figure', '胴体の分解図'],
        ['guide.html#plates', '造形量の計算'],
        ['guide.html#frame-record', '継ぎ目の記録'],
      ],
    ],
  ];
  return (
    groups
      .map(
        ([label, refs]) =>
          heading(label) +
          `<div class="files">${refs.map(([path, text]) => local(path, text, 'external', 'control')).join('')}</div>`,
      )
      .join('') +
    heading('3Dと部品表の対応') +
    `<div class="files">${fileButton('catalog.json')}${fileButton('out/main/bom/placements.json')}</div>` +
    heading('部品表・配線表') +
    `<div class="files">${['parts', 'purchases', 'terminations', 'wire_stock', 'frame_slots'].map((k) => fileButton('docs/main/' + k + '.csv')).join('')}</div>` +
    `<p>表示形状は簡略化しています。実寸確認には図面と原本のCADを使用してください。購入数は機体1台分。販売リンクは購入候補で、価格・在庫・実装受入は未確認です。</p><p>tokoguma, neka-nat and tokoguma contributors　·　3D表示用に変換、本文を抜粋再配置　·　${local('LICENSE', 'ライセンス', 'external')}　·　<a href="https://github.com/neka-nat/tokoguma" target="_blank" rel="noopener noreferrer">ソース ↗</a></p><p class="partCode">GLB ${DATA.modelSha256.slice(0, 12)} · catalog ${DATA.catalogSha256.slice(0, 12)}</p>`
  );
}
