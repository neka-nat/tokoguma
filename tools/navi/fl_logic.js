function activate(act, button) {
  switch (act) {
    case 'part':
      return showPart(active.id);
    case 'diagram':
      return bigImage();
    case 'stack':
      return bigImage(true);
    case 'zoom-drawing': {
      const pane = $('zoomPane');
      const expanded = pane.classList.toggle('expanded');
      button.innerHTML = ico(expanded ? 'fit' : 'zoom') + (expanded ? '全体に戻す' : '図を拡大');
      return;
    }
    case 'close':
      return closeSheet();
    case 'files':
      return openSheet('資料と保存', docsPane(), 'files');
    case 'shortage':
      return listCsv(true);
    case 'stock-csv':
      return listCsv(false);
    case 'checks':
      return testCsv();
    case 'backup':
      return backupData();
    case 'import':
      $('chooseFile').value = '';
      return $('chooseFile').click();
    case 'reset':
      return confirmAction(
        '左前脚の作業記録を初期化しますか',
        'この設計版の手元数、チェック、寸法と記録を消去します。必要な記録は先にJSONに保存してください。',
        '初期化する',
        () => restoreData(emptyData()),
      );
    case 'missing':
      onlyMissing = !onlyMissing;
      return filterStock(true);
    case 'review':
      onlyReview = !onlyReview;
      return filterStock(true);
    case 'showAll':
      onlyMissing = onlyReview = false;
      filterText = '';
      return filterStock(true);
    case 'installed': {
      const ref = prints.get(state.sub);
      choosePart(ref.pick, true);
      if (tinyScreen()) window.scrollTo({ top: 0, behavior: 'instant' });
      return;
    }
    case 'today': {
      const date = $('paper').querySelector('[data-field="date"]');
      date.value = isoStamp();
      updateReport('date', date.value);
      return;
    }
  }
}
function moveView(d) {
  if (d.look) {
    look = d.look;
    drawScene(true);
  } else if (d.scope) {
    selectedScope(d.scope);
    writeHash(false);
  } else if (d.angle) {
    angle = d.angle;
    reverse = false;
    drawScene(true);
  } else if (engine) {
    switch (d.view) {
      case 'in':
        engine.zoom(1.33);
        break;
      case 'out':
        engine.zoom(1 / 1.33);
        break;
      case 'home':
        angle = 'iso';
        reverse = false;
        drawScene(true);
        break;
      case 'turn':
        reverse = !reverse;
        drawScene(true);
        break;
      case 'focus':
        engine.focus(active);
        break;
    }
  }
}
document.addEventListener('click', (e) => {
  const target = e.target.closest('button');
  if (!target || target.disabled) return;
  const d = target.dataset;
  if (d.go) return visit(d.go, d.sub || '', '', true, true, d.short === 'true');
  if (d.measure) return visit('inspect', 'M02', d.measure);
  if (d.item) {
    if ($('drawer').open) closeSheet();
    choosePart(d.item, true);
    if (tinyScreen()) window.scrollTo({ top: 0, behavior: 'instant' });
    return;
  }
  if (d.stockDetail) {
    const r = supplies.get(d.stockDetail);
    openSheet(r.name, stockDetails(r.id), 'stock');
    return;
  }
  if (d.fill) return updateStock(d.fill, need(supplies.get(d.fill)));
  if (d.act) return activate(d.act, target);
  if (d.view || d.look || d.angle || d.scope) return moveView(d);
});
document.addEventListener('input', (e) => {
  const t = e.target,
    d = t.dataset;
  if (t.id === 'spread') {
    drawScene(false);
    return;
  }
  if (t.id === 'stockSearch') {
    filterText = t.value;
    filterStock();
    if (state.page === 'stock' && state.sub) {
      state.sub = '';
      requested = [];
      scope = mounted(active.id) ? 'all' : 'solo';
      drawScene(true);
      writeHash(false);
      persist();
    }
    return;
  }
  if (d.count) {
    const ok = t.validity.valid && /^\d{0,5}$/.test(t.value) && Number.isSafeInteger(Number(t.value));
    t.setAttribute('aria-invalid', !ok);
    if (!ok) {
      t.closest('.supply').querySelector('.lack').textContent = '整数 0〜99999';
      return;
    }
    updateStock(d.count, Number(t.value), t);
  }
  if (d.field) updateReport(d.field, t.value);
});
document.addEventListener('focusout', (e) => {
  const t = e.target;
  if (!t.dataset?.count) return;
  if (t.getAttribute('aria-invalid') === 'true') {
    updateStock(t.dataset.count, state.buy[t.dataset.count], t);
    t.value = state.buy[t.dataset.count] || '';
    t.setAttribute('aria-invalid', 'false');
    notify('手元数は0〜99999の整数です。変更前の有効な値に戻しました。');
  }
  if (onlyMissing) setTimeout(flushFiltered, 170);
});
document.addEventListener('change', (e) => {
  const t = e.target,
    d = t.dataset;
  if (t.id === 'jump') return visit(t.value);
  if (t.id === 'pick') return choosePart(t.value, true);
  if (t.id === 'chooseFile') return void importData(t.files[0]);
  if (d.field && state.reports[state.sub][d.field] !== t.value) return updateReport(d.field, t.value);
  if (d.tick) {
    state.done[d.tick] = t.checked;
    drawRail();
    persist();
    const button = $('paper').querySelector('[data-sub="' + d.tick + '"]');
    if (button) {
      const fresh = document.createElement('div');
      fresh.innerHTML = renderPaper();
      const reset = fresh.querySelector('[data-sub="' + d.tick + '"]');
      if (reset) button.innerHTML = reset.innerHTML;
    }
  }
});
$('skip').addEventListener('click', scrollPaper);
$('drawer').addEventListener('click', (e) => {
  if (e.target === $('drawer') && e.target === document.elementFromPoint(e.clientX, e.clientY)) {
    const rect = e.target.getBoundingClientRect();
    if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom)
      closeSheet();
  }
});
$('drawer').addEventListener('close', () => {
  if ($('drawer').open) return;
  $('sheetBody').replaceChildren();
  if ($('message').parentNode === $('drawer')) {
    $('message').hidden = true;
    document.body.appendChild($('message'));
  }
  flushFiltered();
  saveStatus();
});
$('decline').addEventListener('click', () => {
  todo = null;
  $('confirm').close();
});
$('accept').addEventListener('click', () => {
  const fn = todo;
  todo = null;
  $('confirm').close();
  if (fn) fn();
});
$('confirm').addEventListener('cancel', () => {
  todo = null;
});
window.addEventListener('hashchange', () => restoreLocation(false));
window.addEventListener('storage', (e) => {
  if ((e.key === null || e.key === storeName) && e.newValue !== mirror) {
    collision = true;
    saveStatus();
    notify('別の画面で記録が変わりました。保存を停止しました。この画面の内容はJSONに保存できます。');
  }
});
function startBench() {
  $$('[data-icon]').forEach((i) => (i.innerHTML = ico(i.dataset.icon)));
  $('jump').innerHTML = seq.map(([key, label]) => `<option value="${key}">${esc(label)}</option>`).join('');
  buildPickList();
  loadLocal();
  restoreLocation(true);
  if (lastNotice) notify(lastNotice);
  launchView().then(() => {
    document.body.dataset.scene = unavailable ? 'image' : 'cad';
  });
}
startBench();
