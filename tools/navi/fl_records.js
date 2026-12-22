const checkTargets = {
  M01: ['J04', 'J03'],
  M02: ['hfe', 'crank', 'fin'],
  M03: ['shoe'],
  M04: ['crank'],
  M05: ['stud', 'eye', 'bush', 'lever', 'J02'],
  M06: ['shims', 'axle'],
  M07: ['pad'],
};
const testNames = ['試験片', '出力座', '二面幅', '穴の残り厚さ', 'ロッド芯間', '膝の積層', '足先'];
const pinCoordinate = (p) => p.metal + '　X ' + Number(p.x.toFixed(3)) + '　Z ' + p.z;
function insertHelp() {
  return (
    boxNote(
      'TEC-M6-12.7の最小穴深さ14 mmは、J03と下腿の設計深さと同じです。圧入前に両方の径、深さ、周囲の肉厚を実測します。',
      true,
    ) +
    filesRow(
      frag(supplies.get('m6i').reference, 'TEC型 下穴寸法表', 'open'),
      hit('data-stock-detail="m6i"', 'M6インサート', 'plain outlined', 'cart'),
    )
  );
}
const taskRoute = (k) => D.steps.find((g) => g.tasks.some((t) => t.id === k));
function jumpTo(page, sub, label, cls = 'plain outlined', ic = 'right') {
  return hit(`data-go="${page}" data-sub="${esc(sub)}"`, esc(label), cls, ic);
}
function goBuild(id) {
  if (taskBy.has(id)) return jumpTo(taskRoute(id).id, id, taskBy.get(id).title);
  if (prints.has(id))
    return jumpTo(prints.get(id).job.plate < 3 ? 'trial' : 'print', id, prints.get(id).title);
  return jumpTo('metal', id, metals.get(id).title);
}
function fld(r, k, title, tip = '', cls = '') {
  const attr = `data-field="${k}" maxlength="${longText(k) ? 700 : 128}" placeholder="${esc(tip)}"`;
  return `<label class="entry ${cls}"><span>${esc(title)}</span>
 ${
   longText(k)
     ? `<textarea ${attr} rows="2">${esc(r[k])}</textarea>`
     : `<input type="${k === 'date' ? 'date' : 'text'}" ${attr} value="${esc(r[k])}">`
 }</label>`;
}
function inspectPage() {
  const m = tests.get(state.sub),
    r = state.reports[m.code],
    i = D.tests.indexOf(m);
  const back = beforeTest
    ? jumpTo(beforeTest.page, beforeTest.sub, beforeTest.label + 'に戻る', 'plain outlined backWork', 'back')
    : '';
  return (
    back +
    kicker('左前脚　/　検査 ' + m.code, '寸法を記録する') +
    `<div class="tests">${D.tests.map(({ code }, j) => `<button type="button" data-go="inspect" data-sub="${code}" aria-pressed="${code === m.code}"><b>${code}</b>${testNames[j]}<span data-report="${code}"></span></button>`).join('')}</div>
 <section class="currentTask"><small>検査 ${m.code}　/　部品番号とは別</small><h2>${esc(m.item)}</h2><p>${esc(m.how)}</p></section>
 ${m.code === 'M06' ? `<button class="stack" data-act="stack"><img alt="膝軸の積層とロッド取付部を拡大" src="${D.links.stack}"></button>` : ''}
 ${m.code === 'M05' ? filesRow(goBuild('J02'), goBuild('stud')) : ''}
 ${['M01', 'M07'].includes(m.code) ? insertHelp() : ''}
 ${sectionTitle('実測値', 'mm')}
 ${aux('参考値は設計時の目安です。許容差と判定基準は別途確認してください。')}
 <div class="measurement">
 <div class="measHead"><span>測定箇所</span><span>参考値</span><span>実測値</span></div>
 ${m.fields
   .map((f, j) => {
     const heading = f.point && f.point !== m.fields[j - 1]?.point;
     const pin = heading ? leg.find((o) => o.pin?.site === f.point) : null;
     const end = f.point && f.point !== m.fields[j + 1]?.point;
     return (
       (heading
         ? `<div class="pinHeading" data-place="${f.point}"><b>${pin.title}<small>${pinCoordinate(pin.pin)}</small></b>${partBtn(pin.id, 'このピンを見る')}</div>`
         : '') +
       `<label><span>${esc(f.title)}</span><span>${f.ref ?? '—'}</span><input type="text" inputmode="decimal" maxlength="12" aria-label="${esc(f.point + ' ' + f.title)}の実測値 mm" data-field="${f.id}" value="${esc(r[f.id])}" placeholder="mm"></label>` +
       (end ? `<div data-pin-result="${f.point}" aria-live="polite"></div>` : '')
     );
   })
   .join('')}
 </div>
 <div id="derived" aria-live="polite"></div>
 ${sectionTitle('検査の記録', 'この項目のみ')}
 ${fld(r, 'notes', '所見・追加の測定値', '測定箇所、数値と単位、回転の重さなど')}
 <div class="twoCols">${fld(r, 'type', '型式・版', '型番、ロット、脚の版')}${fld(r, 'person', '記録者')}
 ${fld(r, 'date', '測定日')}<div class="btnCell">${hit('data-act="today"', '今日を入力')}</div></div>
 ${fld(r, 'condition', '条件・姿勢', '測定器、基準面、仮締めの状態など')}
 ${fld(r, 'log', '原ログの参照名', '写真番号、記録ファイル名など')}
 ${fld(r, 'basis', '判定基準の出典', '図面番号、確認済みの仕様と公差など')}
 ${fld(r, 'issue', '見直し点', '保留理由や再測定が必要な項目')}
 <div class="twoCols"><label class="entry"><span>作業者の判定</span><select data-field="status">${marks.map((v) => `<option ${r.status === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>${fld(r, 'reviewer', '確認者')}</div>
 <div id="verdict" aria-live="polite"></div>
 ${aux('照合済みの記録を変更すると未判定に戻ります。数値から合否は決めません。')}
 ${filesRow(hit('data-act="checks"', '検査7項目 CSV', 'plain outlined', 'save'), pdf('paper', i === 1 ? 3 : i < 4 ? 5 : 6, '紙で記録'), pdf('inspection', 2, '原本の検査票'))}
 ${back}
 ${sectionTitle('関連する作業')}
 ${filesRow(...checkTargets[m.code].map(goBuild))}`
  );
}
function showResults() {
  const code = state.sub,
    r = state.reports[code];
  const val = compare(code, r),
    errors = invalidInputs(code, r);
  const issue = errors.length
    ? boxNote('数値を確認してください。0以上の値を整数4桁、小数4桁までで入力します。', true)
    : '';
  for (const { id } of tests.get(code).fields) {
    const input = document.querySelector('#paper [data-field="' + id + '"]');
    input.setAttribute('aria-invalid', String(errors.some((f) => f.id === id)));
  }
  const show = (vals) =>
    vals.length ? `<div class="derived">${vals.map(([name, mm]) => row(name, mm)).join('')}</div>` : '';
  if (code === 'M02') {
    $$('[data-pin-result]').forEach((el) => {
      const site = el.dataset.pinResult;
      const vals = val.filter(([label]) => label.startsWith(site + ' '));
      const length = readNumber(r[site + 'pinL']),
        out = readNumber(r[site + 'stick']);
      const impossible = length !== null && out !== null && length <= out;
      const bottom = vals.some(([, , n]) => n <= 0);
      let caution = '';
      if (impossible) caution = '出代が全長以上です。ピンの長さと基準面を再確認してください。';
      else if (bottom)
        caution =
          '穴底までの残りが0 mm以下です。底当たりの可能性があるため、穴深さと出代を再確認してください。';
      el.innerHTML = show(vals) + (caution ? boxNote(caution, true) : '');
    });
    $('derived').innerHTML =
      issue +
      aux(
        '6本分の数値と各穴底の残りは検査CSVのM02にまとめます。負の残りが出たら底当たりを確認してください。',
      );
  } else {
    const insert =
      code === 'M01'
        ? val.some(([, , n]) => n < 0)
        : code === 'M07' && readNumber(r.pilotDepth) !== null && readNumber(r.pilotDepth) < 14;
    const caution = insert
      ? boxNote(
          'TEC型の最小穴深さに届かない箇所があります。採用品の寸法表と測定箇所を再確認してください。',
          true,
        )
      : '';
    $('derived').innerHTML =
      issue + caution + (val.length ? show(val) : aux('必要な実測値がそろうと、差や残り寸法を計算します。'));
  }
  const s = statusOf(code),
    remaining = outstanding(code, r);
  $('verdict').innerHTML = boxNote(
    s + (remaining ? '　要記入　' + remaining : '　この項目に対する手動の判定です。'),
    s !== '照合済み',
  );
  $$('[data-report]').forEach((el) => {
    const v = statusOf(el.dataset.report);
    el.textContent = v === '照合済み' ? '✓' : v === marks[0] ? '' : '!';
    el.setAttribute('aria-label', v);
    el.title = v;
  });
}
function checklistMenu() {
  return D.tests
    .map((m, i) => {
      const s = statusOf(m.code),
        warning = s !== '照合済み';
      return `<button class="indexRow" data-go="inspect" data-sub="${m.code}"><b>${m.code}</b><span>${testNames[i]}</span><small class="${warning ? 'warm' : 'cold'}">${esc(s)}</small>${ico('right')}</button>`;
    })
    .join('');
}
function recordButtons() {
  return filesRow(
    hit('data-act="backup"', '記録を保存（JSON）', 'primary', 'save'),
    hit('data-act="import"', 'JSONから復元', 'plain outlined', 'folder'),
  );
}
function backupInfo() {
  return `<div class="backups"><b class="storageDetail"></b>
 <p>同じブラウザーのこの場所に1件記録します。別端末・別のZIP・移動後にはJSONを使ってください。手元数や氏名、所見も含みます。外部へは送信しません。</p>
 ${recordButtons()}</div>`;
}
function summaryPage() {
  const short = D.stock.filter(lack),
    ok = progress('inspect')[0],
    scores = seq.slice(0, 10);
  const checked = tasks.filter((t) => state.done[t.id]).length;
  return (
    kicker('FL　/　作業の記録', '記録をまとめる') +
    `<div class="estimates"><div>${output(short.length, '品目')}<span>数量不足</span></div>
 <div>${output(checked, ' / 15')}<span>組立の記録</span></div>
 <div>${output(ok, ' / 7')}<span>照合済み</span></div></div>
 ${backupInfo()}
 ${filesRow(hit('data-act="shortage"', '不足分 CSV', 'plain outlined', 'save'), hit('data-act="stock-csv"', '購入全件 CSV', 'plain outlined', 'save'), hit('data-act="checks"', '検査 CSV', 'plain outlined', 'save'))}
 ${boxNote('この記録は左前脚の仮組み用です。チェック済みでも、機体への取付、荷重、通電や動作の可否は判断できません。', true)}
 ${sectionTitle('準備と組立', '未完了の作業に戻れます')}
 <div class="indices">${scores
   .map(([page, title, ic]) => {
     const [done, total] = progress(page);
     let sub = firstUnfinished(page);
     return `<button class="indexRow" data-go="${page}" data-sub="${sub}" ${page === 'stock' && short.length ? 'data-short="true"' : ''}>${ico(ic)}<span>${title}</span><small class="${done === total ? 'cold' : 'warm'}">${done} / ${total}</small>${ico('right')}</button>`;
   })
   .join('')}</div>
 ${sectionTitle('検査の状況', '判定は手動')}
 <div class="indices">${checklistMenu()}</div>
 ${sectionTitle('印刷して現場で使う')}
 ${filesRow(pdf('paper', 1, '作業票 6枚'), pdf('inspection', 2, '機体の検査票'))}
 ${aux('紙の作業票は未記入のひな形です。記入済みの数値は検査CSVとJSONに含まれます。')}`
  );
}
function docsPane() {
  return (
    backupInfo() +
    filesRow(hit('data-act="reset"', '作業記録を初期化', 'plain danger')) +
    sectionTitle('左前脚 1本分') +
    filesRow(
      pdf('paper', 1, '作業票 PDF'),
      file('project', '6面 A1 mini'),
      file('list', '購入リスト'),
      file('print-list', '造形リスト'),
      file('metal-list', '加工リスト'),
      file('bill', '脚と機体の内訳'),
      file('blank', '未記入の検査表'),
    ) +
    sectionTitle('記入済みの表') +
    filesRow(
      hit('data-act="shortage"', '不足分 CSV', 'plain outlined', 'save'),
      hit('data-act="stock-csv"', '購入全件 CSV', 'plain outlined', 'save'),
      hit('data-act="checks"', '検査7項目 CSV', 'plain outlined', 'save'),
    ) +
    aux('注文コードの先頭のゼロを保持するには、表計算ソフトで文字列として読み込んでください。') +
    sectionTitle('設計資料と図面') +
    filesRow(frag('guide.html#guide-assembly', '組立ガイドを読む'), frag('guide.html#guide-safety', '安全上の注意')) +
    filesRow(
      pdf('leg-assembly', 1, '脚の組立図'),
      pdf('fit', 1, '原寸図'),
      pdf('inspection', 2, '検査票'),
      file('leg-step', '左脚 STEP'),
      file('leg-glb', '左脚 GLB'),
      file('holes', '加工穴表'),
    ) +
    filesRow(
      file('part-bom', '機体の製作表'),
      file('buy-bom', '機体の購入表'),
      file('tool-bom', '治具一覧'),
      file('original-inspection', '全検査 CSV'),
    ) +
    sectionTitle('設計の出典と版') +
    `<p>tokoguma, neka-nat and tokoguma contributors。左前脚用に3Dの選択単位、造形プレート、手順、購入表と検査欄を再構成しました。販売候補は入数・適合・在庫を購入前に確認してください。</p>
 ${filesRow(frag('https://github.com/neka-nat/tokoguma', '設計元', 'open'), file('LICENSE', 'ライセンス'), ...['CERN-OHL-P-2.0', 'CC-BY-4.0', 'MIT'].map((k) => file('LICENSES/' + k + '.txt', k)))}
 <p class="hashInfo">左前脚の設計版 ID <code>${D.edition}</code>6面版 3MF　SHA-256 <code>${D.plateHash}</code></p>`
  );
}
function rodOrder() {
  return (
    sectionTitle('ロッド1組の内訳', '切断不要') +
    `<div class="rodOrder">${['stud', 'm6n', 'endphs']
      .map((k) => {
        const v = supplies.get(k);
        return `<div><span>${esc(v.name)}</span><b>${fmtQ(v.qty, v)}</b>${frag(v.url, v.code, 'open', 'vendor')}</div>`;
      })
      .join('')}</div>` +
    aux('両端とも右ねじです。芯間は締結後に再測定します。') +
    filesRow(goBuild('J02'), checkLink('M05'))
  );
}
function partDetails(id) {
  const o = parts.get(id),
    k = o.lines[0],
    p = prints.get(k),
    m = metals.get(k);
  const assembly = p ? parts.get(p.pick) : o,
    back = assembly.id.startsWith('FL/') && assembly.parent;
  const ops = tasks.filter((t) => t.group.includes(assembly.id));
  const checks = new Set([
    ...(p ? ['M01'] : []),
    ...ops.flatMap((t) => taskRoute(t.id).checks),
    ...(k === 'J02' ? ['M05'] : []),
  ]);
  const rod = ['rod_end', 'tie_rod'].includes(k);
  if (rod) checks.delete('M05');
  const stockIds = [...o.stockIds];
  if (k === 'J03') stockIds.push('m3i', 'm6i', '608', 'axle');
  const info = o.lines
    .map((key) => {
      const c = D.catalog[key];
      if (!c) return '';
      return `<div class="bomBox"><b>${esc(c.name)}</b><code>${esc(key)}</code>
   ${row('左前脚の表から', D.needs[key] + '　/　機体1台 ' + c.qty)}
   ${D.frame[key] ? row('胴体へ取り付けるとき', '別に ＋' + D.frame[key]) : ''}
   <p>${esc(c.spec)}</p>${aux(c.note)}</div>`;
    })
    .join('');
  return `<div class="kicker">${id.startsWith('bed/') ? '造形方向　/　' : ''}${esc(id)}</div>
 ${
   o.pin
     ? `<p>${pinCoordinate(o.pin)} mm。単品STEPの座標。表示はモーター側から突き出す約5 mmの部分です。ピン本体は全長10 mmです。</p>
 ${filesRow(hit('data-measure="' + o.id + '"', 'このピンの実測値を記録', 'primary', 'ruler'), file('holes', '加工穴表'))}`
     : ''
 }
 ${
   p || m
     ? `<p>${esc((p || m).notes)}</p>
 ${row('参考外形', (p || m).dims.join(' × ') + ' mm')}
 ${fileParts(p || m)}${filesRow(goBuild(k), p ? file('project', 'A1 mini 6面') : '')}`
     : ''
 }
 ${
   stockIds.length
     ? sectionTitle(k === 'J03' ? '試験で使う部材' : '購入と手元数', '左前脚 1本と試験・治具') +
       stockIds.map((s) => stockInfo(supplies.get(s))).join('') +
       filesRow(...stockIds.map((s) => jumpTo('stock', s, supplies.get(s).name + 'の行へ')))
     : ''
 }
 ${rod ? rodOrder() : ''}
 ${ops.length ? sectionTitle('組立作業') + filesRow(...ops.map((t) => goBuild(t.id))) : ''}
 ${checks.size ? filesRow(...Array.from(checks, checkLink)) : ''}
 ${info ? sectionTitle('設計表の内訳') + info + aux('ここは元の部品表の単位です。ねじ・ナット・座金などの購入単位は購入リストで確認します。') : ''}
 ${back ? filesRow(`<a class="plain outlined" href="index.html#view=FL&amp;part=${esc(back)}">${ico('cube')}機体側でこの部品を開く</a>`) : ''}`;
}
function stockDetails(id) {
  const r = supplies.get(id);
  const use = tasks.filter((t) => t.uses[id]);
  return (
    stockInfo(r) +
    filesRow(jumpTo('stock', id, '購入リストで見る')) +
    (use.length
      ? sectionTitle('使う作業') +
        filesRow(...use.map((t) => jumpTo(taskRoute(t.id).id, t.id, t.title + '　' + t.uses[id] + r.unit)))
      : '') +
    (r.extra ? sectionTitle('別枠の用途') + filesRow(goBuild(id === 'jpin' ? 'J02' : 'J03')) : '')
  );
}
