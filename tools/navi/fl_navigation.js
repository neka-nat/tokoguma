// Routes contain public identifiers only. Never put measurements, names, or stock counts in a URL.
const sections = seq.flatMap(([page, title]) => {
  if (groups.has(page)) return groups.get(page).tasks.map((t) => ({ page, sub: t.id, label: t.title }));
  if (page === 'trial' || page === 'print')
    return D.print
      .filter((p) => p.job.plate < 3 === (page === 'trial'))
      .map((p) => ({ page, sub: p.id, label: numbered(p.job.plate) + ' ' + p.title }));
  if (page === 'metal') return D.metal.map((p) => ({ page, sub: p.id, label: p.id + ' ' + p.title }));
  if (page === 'inspect')
    return D.tests.map((m, i) => ({ page, sub: m.code, label: '検査 ' + m.code + ' ' + testNames[i] }));
  return [{ page, sub: '', label: title }];
});
function firstUnfinished(page) {
  const entries = sections.filter((t) => t.page === page);
  const next = entries.find((t, i) => {
    if (page === 'trial' && !state.done[firstRun[i][0]]) return true;
    if (page === 'inspect') return statusOf(t.sub) !== '照合済み';
    return !state.done[t.sub];
  });
  return (next || entries[0]).sub;
}
function writeHash(push = true) {
  const params = new URLSearchParams({ page: state.page });
  if (state.sub) params.set('sub', state.sub);
  if (active) params.set('part', active.id);
  const target = '#' + params.toString().replaceAll('%2F', '/');
  if (target === location.hash) return;
  try {
    history[push ? 'pushState' : 'replaceState'](null, '', target);
  } catch {}
}
function restoreLocation(initial) {
  const params = new URLSearchParams(location.hash.slice(1));
  const info = params.get('part'),
    entry = params.get('page'),
    sub = params.get('sub');
  const id = parts.has(info) ? info : leg.find((o) => o.parent === info)?.id;
  if (initial && !location.hash) return visit(state.page, state.sub, '', false, false);
  if (!entry && parts.has(id)) {
    const task = tasks.find((t) => t.pick === id) || tasks.find((t) => t.group.includes(id));
    if (task) return visit(taskRoute(task.id).id, task.id, id, false, false);
    const k = parts.get(id).lines[0];
    return visit(
      metals.has(k) ? 'metal' : prints.get(k)?.job.plate < 3 ? 'trial' : 'print',
      k,
      id,
      false,
      false,
    );
  }
  return visit(navNames.has(entry) ? entry : 'start', sub || '', id || '', false, false);
}
function drawRail() {
  $('itinerary').innerHTML = renderRail();
  $('jump').value = state.page;
  for (const option of $('jump').options) {
    const [n, t] = progress(option.value);
    option.textContent = navNames.get(option.value) + (t ? '　' + n + '/' + t : '');
  }
}
function drawPager() {
  const i = sections.findIndex(
    (s) => s.page === state.page && (state.page === 'stock' || s.sub === state.sub),
  );
  const prev = sections[i - 1],
    next = sections[i + 1];
  const left = prev ? jumpTo(prev.page, prev.sub, '前へ', 'plain prev', 'back') : '';
  const hint = next ? (next.page === state.page ? '次の作業' : '次へ') : '';
  const right = next
    ? hit(
        `data-go="${next.page}" data-sub="${next.sub}"`,
        `<span><small>${hint}</small>${esc(next.label)}</span>${ico('arrow')}`,
        'primary next',
      )
    : hit('data-act="backup"', '記録を保存（JSON）', 'primary next', 'save');
  $('pager').innerHTML = left + right;
}
function renderPaper() {
  switch (state.page) {
    case 'start':
      return starter();
    case 'stock':
      return stockPage();
    case 'trial':
      return printPage(true);
    case 'print':
      return printPage(false);
    case 'metal':
      return metalPage();
    case 'inspect':
      return inspectPage();
    case 'summary':
      return summaryPage();
    default:
      return chapterPage();
  }
}
let beforeTest = null;
function visit(page, sub = '', id = '', push = true, save = true, short = false) {
  if (!navNames.has(page)) page = 'start';
  const target =
    page === 'stock' && supplies.has(sub)
      ? sub
      : (sections.find((s) => s.page === page && s.sub === sub)?.sub ?? firstUnfinished(page));
  if (page === 'inspect' && state.page !== 'inspect') {
    beforeTest = push ? sections.find((s) => s.page === state.page && s.sub === state.sub) : null;
    if (!id && target === 'M02' && ['outer', 'metal'].includes(state.page) && state.sub !== 'M01')
      id = 'FL/KFE_pin1';
  }
  if (page !== 'inspect') beforeTest = null;
  const workFocus =
    $('paper').contains(document.activeElement) || $('pager').contains(document.activeElement);
  const narrow = tinyScreen();
  const fromPaper = narrow && window.scrollY > 130 && push;
  if ($('drawer').open) closeSheet();
  state.page = page;
  state.sub = target;
  if (page === 'stock' && (target || short)) {
    onlyMissing = short;
    onlyReview = false;
    filterText = '';
  }
  document.title = navNames.get(page) + ' | 左前脚 · tokoguma';
  document.body.dataset.page = page;
  $('paper').innerHTML = renderPaper();
  drawRail();
  drawPager();
  if (page === 'stock') refreshStats();
  if (page === 'inspect') showResults();
  prepareView(id);
  $('paper').scrollTop = 0;
  if (save) persist();
  saveStatus();
  if (push) writeHash();
  if (workFocus) $('paper').focus({ preventScroll: true });
  if (narrow) {
    if (fromPaper) scrollPaper();
    else window.scrollTo({ top: 0, behavior: 'instant' });
  }
  if (page === 'stock' && target) {
    const item = $('orderList').querySelector('[data-supply="' + target + '"]');
    item?.classList.add('located');
    requestAnimationFrame(
      () => item?.isConnected && item.scrollIntoView({ block: 'center', behavior: 'instant' }),
    );
  }
  if (page === 'inspect' && target === 'M02' && id && active.pin && (!narrow || push)) {
    const heading = $('paper').querySelector('[data-place="' + active.pin.site + '"]');
    requestAnimationFrame(
      () => heading?.isConnected && heading.scrollIntoView({ block: 'center', behavior: 'instant' }),
    );
  }
  const spot = $('itinerary').querySelector('[aria-current]');
  if (spot && spot.offsetParent) {
    const el = $('itinerary'),
      r = spot.getBoundingClientRect(),
      p = el.getBoundingClientRect();
    if (r.bottom > p.bottom || r.top < p.top) el.scrollTop += r.top - p.top - 40;
  }
}
function scrollPaper() {
  $('paper').focus({ preventScroll: true });
  if (tinyScreen()) $('paper').scrollIntoView({ block: 'start', behavior: 'instant' });
}
function refreshStats() {
  if ($('stockStats'))
    $('stockStats').textContent = D.stock.filter(matchesStock).length + ' / ' + D.stock.length + '品目';
}
function filterStock(jump = false) {
  if (!$('orderList')) return;
  $('stockSearch').value = filterText;
  selectOn($('filterMissing'), onlyMissing);
  selectOn($('filterReview'), onlyReview);
  $('orderList').innerHTML = stockResults();
  refreshStats();
  pressedChips();
  if (jump) {
    const bar = document.querySelector('.filters');
    if (tinyScreen()) bar.scrollIntoView({ block: 'start', behavior: 'instant' });
    else $('paper').scrollTop += bar.getBoundingClientRect().top - $('paper').getBoundingClientRect().top;
  }
}
function updateStock(id, value, input = null) {
  state.buy[id] = value;
  const r = supplies.get(id);
  $$('[data-supply="' + id + '"]').forEach((card) => {
    card.querySelector('.lack').innerHTML = quantityInfo(r);
    const count = card.querySelector('[data-count]');
    if (count !== input) {
      count.value = value || '';
      count.setAttribute('aria-invalid', 'false');
    }
  });
  if (onlyMissing && $('orderList') && !input) {
    filterStock();
  } else refreshStats();
  if (state.page === 'summary') {
    $('paper').innerHTML = summaryPage();
    saveStatus();
  }
  drawRail();
  persist();
}
function flushFiltered() {
  if (state.page !== 'stock' || !onlyMissing) return;
  const actual = $$('#orderList .supply')
    .map((c) => c.dataset.supply)
    .join('|');
  if (
    actual !==
    D.stock
      .filter(matchesStock)
      .map((r) => r.id)
      .join('|')
  )
    filterStock();
}
function updateReport(k, value) {
  const m = state.reports[state.sub];
  if (k === 'date' && value && !validDay(value)) {
    $('paper').querySelector('[data-field="date"]').value = m.date;
    return notify('年は4桁までで入力してください。');
  }
  const sel = $('paper').querySelector('[data-field="status"]');
  if (k !== 'status' && m[k] !== value && m.status === '照合済み') {
    sel.value = m.status = marks[0];
    notify('照合済みの記録を変更したため、未判定に戻しました。');
  }
  m[k] = value;
  showResults();
  drawRail();
  persist();
}
let timer;
function notify(message) {
  const box = $('message');
  if ($('drawer').open) $('drawer').appendChild(box);
  else document.body.appendChild(box);
  box.textContent = message;
  box.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (box.hidden = true), 5700);
}
function openSheet(title, html, mode = 'info') {
  const el = $('drawer');
  $('sheetHeading').textContent = title;
  $('sheetBody').innerHTML = html;
  el.dataset.mode = mode;
  if (!el.open) el.showModal();
  $('sheetBody').scrollTop = 0;
  pressedChips();
  saveStatus();
}
function closeSheet() {
  if ($('drawer').open) $('drawer').close();
}
function showPart(id) {
  openSheet(parts.get(id).title, partDetails(id));
}
let todo = null;
function confirmAction(title, text, label, fn) {
  $('confirmTitle').textContent = title;
  $('confirmText').textContent = text;
  $('accept').textContent = label;
  todo = fn;
  $('confirm').showModal();
  $('decline').focus();
}
function restoreData(next) {
  closeSheet();
  state = next;
  filterText = '';
  onlyMissing = onlyReview = false;
  visit(state.page, state.sub, '', false, false);
  persist(true);
  writeHash(false);
  notify(canSave ? '作業記録を更新しました。' : 'この画面だけに反映しました。JSONを手元に保存してください。');
}
async function importData(file) {
  if (!file) return;
  try {
    if (file.size > 900000) throw Error('JSONファイルが大きすぎます。');
    const next = readState(await file.text());
    const count = Object.values(next.done).filter(Boolean).length;
    confirmAction(
      '作業記録を復元しますか',
      'チェック済み ' +
        count +
        '件の記録で、この設計版の保存内容を置き換えます。今の記録を残すにはキャンセルし、先にJSONで保存します。',
      '復元する',
      () => restoreData(next),
    );
  } catch (e) {
    notify(e.message || '読み込めませんでした。');
  }
}
function backupData() {
  const data = JSON.stringify(state, null, 2);
  downloadFile(new Blob([data], { type: 'application/json' }), 'tokoguma-FL-' + isoStamp() + '.json');
}
