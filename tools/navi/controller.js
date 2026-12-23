function spreadVector(o) {
  const k = o.id.split('/')[1],
    leg = o.scope;
  if (legs[leg]) {
    let side = leg.endsWith('L') ? 1 : -1;
    if (['all', 'body'].includes(current)) return [leg.startsWith('F') ? 113 : -113, side * 86, -20];
    const y = {
      yoke_in: -42,
      M_HAA: -37,
      HAA_case_M3: -37,
      M_HFE: -18,
      HFE_case_M3: -7,
      M_KFE: 122,
      KFE_case_M3: 81,
      KFE_fin: 91,
      yoke_out: 64,
      bridge: 105,
      thigh: 0,
      HFE_shoe: -6,
      HFE_M4: 3,
      HFE_M3: 5,
      crank: 38,
      KFE_M4: 28,
      rod: 18,
      lever_pin: 1,
      crank_pin: 0,
      crank_spacer: 27,
      lever_spacer: 27,
      lever_bush: 58,
      shank: 43,
      foot: 43,
      shim_inner: -26,
      collar: 0,
      shim_outer_05: 23,
      shim_outer_10: 33,
      axle: -54,
      '608_0': -15,
      '608_1': 13,
    };
    return [0, side * (y[k] ?? 0), k === 'foot' ? -24 : 0];
  }
  if (o.scope === 'frame') {
    if (o.step === 'deck') return [0, 0, k === 'deck' ? 45 : 76];
    if (k.startsWith('front') || k.startsWith('rear'))
      return [(k.startsWith('front') ? 1 : -1) * (k.endsWith('_end') ? 109 : 78), 0, 0];
    if (k.startsWith('clamp_') && o.lines[0] !== 'slot5') return [0, 0, k.endsWith('upper') ? 30 : -30];
    return [0, 0, 0];
  }
  if (current === 'PWR1' || current === 'PDB1') {
    const c = C[o.lines[0]];
    if (o.kind === 'component') return [0, 0, c.side === 'Bottom' ? -12 : 12];
    return [0, 0, 0];
  }
  if (current === 'tray')
    return [0, 0, k === 'battery_tray' ? -47 : k === 'liner' ? -23 : k === 'pack' ? 20 : 0];
  if (o.scope === 'cover' && k === 'guard') return [0, 0, 250];
  return [
    0,
    0,
    { cassette: -80, battery_mounts: -54, columns: 94, radiator: 145, cover: 196, electronics: 80, power: 0 }[
      o.scope
    ] || 0,
  ];
}
function setSpread(value, doRender = true) {
  $('spread').value = value;
  $('pct').textContent = value + '%';
  if (doRender) draw(false);
}
function draw(fit = false) {
  const route = active?.kind === 'route';
  const run = route ? unique(byRoute[sel].flatMap((w) => w.routes.map((id) => byLine['wire/' + id][0]))) : [];
  const share = active && byLine[sel].length > 1 && active.kind !== 'datum' &&
    (active.kind !== 'set' || active.lines.includes('button'));
  if (!share && solo === 'same') solo = '';
  const soloed = solo && active;
  const vis = soloed
    ? solo === 'same'
      ? byLine[sel]
      : route ? run : [active]
    : idsByScope[current].filter(
        (o) =>
          (o.kind !== 'route' || current === 'routes' || run.includes(o)) &&
          (o.kind !== 'datum' || o === active) &&
          !(current === 'deck' && o.step !== 'deck'),
      );
  const others =
    mode === 'step'
      ? vis
          .filter((o) => o.stepIds.includes(guideId) && o !== active && o.kind !== 'component' && o.kind !== 'route')
          .map((o) => o.id)
      : run.filter((o) => o !== active).map((o) => o.id);
  $('view').value = current;
  $('focus').disabled = no3d || !active;
  $('isolate').disabled = no3d || !active;
  $('same').disabled = no3d || !(share || route);
  $('tag').disabled = no3d || !active;
  $('isoBadge').hidden = !soloed;
  $('spread').disabled = no3d || !!solo || current === 'routes' || route;
  pressed($('isolate'), solo === 'one');
  pressed($('same'), route ? current === 'all' && !solo : solo === 'same');
  $('isolate').querySelector('span').textContent = solo === 'one' ? '戻す' : '単独表示';
  $('same').querySelector('span').textContent = route
    ? (current === 'all' && !solo ? '配線に戻る' : '機体に重ねる')
    : solo === 'same' ? '戻す' : '同じ部品';
  $('same').title = route ? '配線と機体を重ねて確認' : '機体上の同じ品目をすべて表示';
  const ex = $('spread').disabled ? 0 : Number($('spread').value);
  $('pct').textContent = ex + '%';
  $('hint').textContent = no3d
    ? '3D非対応のため機体の全体図を表示中'
    : !active
      ? '選択中の品目に独立した形状はありません'
      : ex
        ? '分解は説明用の配置です。実寸・取付軌道とは異なります。'
        : solo === 'same'
          ? '同じ部品の配置を表示しています'
          : 'クリックで選択　ドラッグで回転　ホイールで拡大縮小';
  $('modeHint').textContent =
    solo === 'one' ? '単独表示' : current === 'routes' ? '経路の中心線' : active ? '選択箇所を透過表示' : '';
  if (fit || !renderer) all('[data-angle]').forEach((el) => pressed(el, el.dataset.angle === boardView));
  if (!renderer) return;
  const turn = angles[boardView] || mainAngles[current === 'mount' && chosenLeg !== 'FL' ? chosenLeg : current];
  renderer.spread(ex / 100, spreadVector);
  renderer.set(vis, active, others, turn, fit);
}
function changed(v, visible, obj, mag) {
  const line = $('line'),
    tag = $('tag');
  const w = v.w / v.dpr,
    h = v.h / v.dpr;
  if (!obj || visible.length === 1) {
    line.style.display = 'none';
    tag.hidden = true;
  } else {
    const [x, y] = v.project(obj.o.map((m, i) => m + v.positions(obj)[i]));
    const seen = x > 0 && x < w && y > 0 && y < h;
    tag.hidden = !seen;
    line.style.display = seen ? 'block' : 'none';
    if (seen) {
      tag.querySelector('span').textContent = (legs[obj.scope] ? obj.scope + '  /  ' : '') + obj.title;
      tag.setAttribute('aria-label', obj.title + 'を拡大表示');
      const tw = tag.offsetWidth,
        th = tag.offsetHeight;
      const length = Math.min(87, w * 0.15);
      const side = x + tw + length < w - 10 ? 1 : -1;
      const tx = Math.max(7, Math.min(w - tw - 6, x + side * length - (side === 1 ? 0 : tw)));
      const ty = Math.min(h - th - 12, Math.max(10, y + (y > 100 ? -71 : 56) - th / 2));
      tag.style.left = tx + 'px';
      tag.style.top = ty + 'px';
      let xx = tx + (side === 1 ? 3 : tw - 3),
        yy = ty + th * 0.5;
      const dot = line.querySelector('circle');
      dot.setAttribute('cx', x);
      dot.setAttribute('cy', y);
      line.querySelector('path').setAttribute('d', `M${x} ${y} L${xx - side * 15} ${yy} H${xx}`);
    }
  }
  const axes = $('axes');
  axes.innerHTML = v.z
    .map((z, i) => ({ i, z }))
    .sort((a, b) => a.z - b.z)
    .map(({ i }) => {
      const x = 42 + v.x[i] * 23,
        y = 40 - v.y[i] * 23;
      return `<path d="M42 40L${x} ${y}" stroke="${tones[i]}" stroke-width="1.65"/><circle cx="${x}" cy="${y}" r="2.5" fill="${tones[i]}"/><text x="${42 + v.x[i] * 33}" y="${44 - v.y[i] * 33}" text-anchor="middle" fill="${tones[i]}">${'XYZ'[i]}</text>`;
    })
    .join('');
}
function selectionHash() {
  const hash = new URLSearchParams({ view: current, part: active?.id || 'line:' + sel });
  if (!active?.leg && (current === 'mount' || (mode === 'step' && guideId === 'spine'))) hash.set('leg', chosenLeg);
  if (active && active.lines[0] !== sel) hash.set('line', sel);
  if (mode === 'step') hash.set('step', guideId);
  return '#' + hash.toString().replaceAll('%2F', '/');
}
function syncURL() {
  const dest = selectionHash() + (wireDialog.open ? '&panel=wiring' : '');
  if (location.hash === dest) return;
  try {
    history.replaceState(null, '', dest);
  } catch {}
}
function shareSelection() {
  // Strip search parameters and keep local usernames and folders out of copied links.
  const local = location.protocol === 'file:';
  const page = local ? 'index.html' : location.origin + new URL('index.html', location.href).pathname;
  $('shareUrl').value = page + selectionHash();
  $('shareItem').textContent = mode === 'step' ? G[guideId].title : active?.title || nameOf(sel);
  $('shareHint').textContent = local
    ? '同じ版のZIPで使う相対リンクです。展開先の index.html を開き、アドレスの index.html 以降を置き換えてください。'
    : '同じ版の部品と工程を開きます。カメラの向きや分解量は保存されません。';
  $('copyResult').textContent = '';
  $('share').showModal();
  $('shareUrl').focus();
  $('shareUrl').select();
}
$('copyLink').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('shareUrl').value);
    $('copyResult').textContent = 'リンクをコピーしました。';
  } catch {
    $('shareUrl').focus();
    $('shareUrl').select();
    $('copyResult').textContent = '選択したリンクを手動でコピーしてください。';
  }
};
$('closeShare').onclick = () => $('share').close();
function restoreURL() {
  // Keep links saved from older CAD archives working after the manual moved.
  if (DATA.manualIds.includes(location.hash.slice(1))) {
    location.replace('guide.html' + location.hash);
    return;
  }
  const input = new URLSearchParams(location.hash.slice(1));
  if (wireDialog.open) wireDialog.close();
  restoreSelection(input);
  if (input.get('panel') === 'wiring') openWiring();
}
function restoreSelection(input) {
  const inputId = input.get('part'),
    id = Object.hasOwn(DATA.aliases, inputId) ? DATA.aliases[inputId] : inputId,
    leg = Object.hasOwn(legs, input.get('leg')) ? input.get('leg') : defaultLeg,
    step = input.get('step'),
    v = input.get('view');
  $query.value = '';
  setSpread(0, false);
  if (id && !occ.has(id) && !(id.startsWith('line:') && Object.hasOwn(C, id.slice(5)))) {
    sel = 'tie_rod';
    active = null;
    current = 'all';
    mode = 'part';
    nav = 'tree';
    solo = '';
    boardView = 'iso';
    guideId = 'rod';
    updateNav();
    draw(true);
    $('hint').textContent = 'この版に該当する部品がありません。';
    $info.innerHTML = warn('リンク先の部品はこの版にありません。機体構成または部品表から選択してください。');
    all('[data-detail]').forEach((b) => (b.disabled = true));
    $('permalink').disabled = true;
    return;
  }
  all('[data-detail]').forEach((b) => (b.disabled = false));
  if (id?.startsWith('line:') && Object.hasOwn(C, id.slice(5))) {
    // A BOM-only item has no occurrence from which to recover the surrounding view.
    active = null;
    rememberLeg(leg);
    current = Object.hasOwn(scopes, v) ? v : 'all';
    boardView = preferredAngle();
    solo = '';
    showLine(id.slice(5));
    return;
  }
  if (occ.has(id)) {
    active = occ.get(id);
    rememberLeg(active.leg || leg);
    current = Object.hasOwn(scopes, v) && scopes[v][2](active) ? v : suggested(active);
    sel = active.lines.find((k) => k === input.get('line')) || active.lines[0];
    guideId = active.step;
    mode = 'part';
    nav = 'tree';
    pickOpen = current;
    solo = '';
    boardView = preferredAngle();
  }
  if (Object.hasOwn(G, step)) {
    if (!id) {
      active = null;
      rememberLeg(leg);
      current = 'all';
    }
    nav = 'guide';
    goGuide(step, false);
    return;
  }
  if (!id && Object.hasOwn(scopes, v)) {
    chooseScope(v);
    return;
  }
  if (!id && !step && ready) {
    nav = 'tree';
    selectObj(occ.get(presets.all), { scope: 'all', fit: true });
    return;
  }
  updateNav();
  revealNav();
  detail();
  draw(true);
}
function showOccurrence(id, place = false) {
  const obj = occ.get(id);
  if (!obj) return;
  if (nav === 'guide') nav = 'tree';
  const scoped = (current === 'all' && !place) || (scopes[current][2](obj) && !place);
  const scope = scoped ? current : current === 'all' && place ? 'all' : suggested(obj);
  const part = place && obj.lines.includes(sel) ? sel : obj.lines[0];
  selectObj(obj, { scope, part, fit: obj.kind === 'component' || (place && current !== 'all') });
}
function showDetails() {
  if (nav === 'guide') {
    nav = 'tree';
    pickOpen = current;
    updateNav();
    revealNav();
  }
  mode = 'part';
  guideId = active?.step || C[sel].guide;
  detail();
  draw(false);
  syncURL();
}
function onPick(obj) {
  const was = solo === 'same';
  rememberLeg(obj.leg);
  const scope = scopes[current][2](obj) ? current : suggested(obj);
  const prev = solo;
  solo = '';
  active = obj;
  current = scope;
  if (!was || !obj.lines.includes(sel)) sel = obj.lines[0];
  mode = 'part';
  guideId = obj.step;
  if (was) solo = 'same';
  if (nav === 'guide') nav = 'tree';
  if ($query.value) $query.value = '';
  if (current !== 'all') pickOpen = current;
  if (prev === 'one') solo = 'one';
  finishSelection(false);
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b || b.disabled) return;
  const d = b.dataset;
  if (d.tab) {
    const mobile = b.closest('.mobileChooser');
    setNav(d.tab);
    if (mobile) listOpen();
    return;
  }
  if (d.calc) return openTable(outIndex[+d.calc]);
  if (b.hasAttribute('data-shops')) {
    $('wireShops').focus({preventScroll: true});
    return $('wireShops').scrollIntoView({block: 'start'});
  }
  if (b.hasAttribute('data-wiring') || b.id === 'openWiring') return openWiring(b.id !== 'openWiring');
  if (d.line) {
    if (wireDialog.open) {
      wireDialog.close();
      $query.value = '';
      nav = 'tree';
    }
    return showLine(d.line);
  }
  if (d.occ) return showOccurrence(d.occ);
  if (d.scope) return chooseScope(d.scope);
  if (d.leg && G[guideId].focusByLeg[d.leg]) {
    if (active?.leg === d.leg) return;
    // Preserve the selected part across a hand change whenever the same part exists.
    const peer = legs[active?.scope]
      ? occ.get(active.id.replace(/^[A-Z]{2}\//, d.leg + '/'))
      : byLine[sel].find((o) => o.leg === d.leg && o.step === 'attach');
    active = peer || occ.get(G[guideId].focusByLeg[d.leg]);
    return goGuide(guideId);
  }
  if (d.step) {
    nav = 'guide';
    $query.value = '';
    return goGuide(d.step);
  }
  if (d.place) return showOccurrence(d.place, true);
  if (d.detail === 'step') {
    nav = 'guide';
    $query.value = '';
    return goGuide(guideId, true);
  }
  if (d.detail === 'part') return showDetails();
  if (d.angle) {
    boardView = d.angle;
    draw(true);
    return;
  }
  switch (b.id) {
    case 'permalink':
      shareSelection();
      break;
    case 'library':
      showLibrary();
      break;
    case 'closeShelf':
      $('shelf').close();
      break;
    case 'closeList':
      listClose();
      break;
    case 'openList':
      listOpen(true);
      break;
    case 'focus':
    case 'tag':
      if (active) renderer?.focus(active);
      break;
    case 'home':
      boardView = preferredAngle();
      setSpread(0, false);
      draw(true);
      break;
    case 'zoomin':
      renderer?.zoom(1.32);
      break;
    case 'zoomout':
      renderer?.zoom(1 / 1.32);
      break;
    case 'restore':
    case 'isolate':
    case 'same': {
      if (b.id === 'same' && active?.kind === 'route') {
        const scope = current === 'all' && !solo ? 'routes' : 'all';
        return selectObj(active, {scope, fit: true});
      }
      const id = b.id === 'isolate' ? 'one' : b.id === 'same' ? 'same' : '';
      solo = solo === id ? '' : id;
      setSpread(0, false);
      draw(true);
      break;
    }
  }
});
$('spread').addEventListener('input', (e) => setSpread(+e.target.value));
$('view').addEventListener('change', (e) => chooseScope(e.target.value));
$('category').addEventListener('change', () => updateNav(true));
$query.addEventListener('input', () => updateNav(true));
$query.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') $nav.querySelector('button[data-line]')?.click();
  if (e.key === 'Escape' && $query.value) {
    e.preventDefault();
    e.stopPropagation();
    $query.value = '';
    updateNav(true);
  }
});
$('shade').onclick = listClose;
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $('browser').classList.contains('open')) listClose();
  if (
    e.key === '/' &&
    !e.metaKey &&
    !e.ctrlKey &&
    !e.altKey &&
    !wireDialog.open &&
    !$('shelf').open &&
    !$('share').open &&
    !$('sheet').open &&
    e.target !== $query
  ) {
    e.preventDefault();
    listOpen(true);
    $query.focus();
    $query.select();
  }
});
window.addEventListener('resize', () => {
  if (!isSmall()) listClose();
});
// Selection works before the asynchronous renderer finishes loading.
window.addEventListener('hashchange', restoreURL);
function fallback() {
  if (no3d) return;
  $('fallback').src = $('fallback').dataset.src;
  no3d = true;
  $('cad').hidden = true;
  $('fallback').hidden = false;
  $('line').style.display = 'none';
  $('directions').hidden = true;
  $('loading').hidden = true;
  $('tag').hidden = true;
  $('zoomTools').hidden = true;
  $('orient').hidden = true;
  $('hint').textContent = '3D非対応のため機体の全体図を表示中';
  $('fallback').insertAdjacentHTML(
    'afterend',
    '<div style="position:absolute;bottom:8px;left:12px;font-size:12px;background:#fff;padding:5px 9px;border-radius:5px">機体の参考図 ・ 3D非対応</div>',
  );
  document.body.dataset.scene = 'poster';
  renderer = null;
  draw();
}
async function start() {
  restoreURL();
  ready = true;
  try {
    $('cad').addEventListener('orbit', () => all('[data-angle]').forEach((el) => pressed(el, false)));
    $('cad').addEventListener('viewhome', () => $('home').click());
    $('cad').addEventListener('webglcontextlost', fallback, { once: true });
    const payload = $('geometry').textContent;
    $('geometry').textContent = '';
    renderer = await createScene($('cad'), payload, O, changed);
    renderer.onSelect(onPick);
    $('loading').hidden = true;
    draw(true);
    document.body.dataset.scene = '3d';
  } catch (e) {
    console.warn('WebGL unavailable.', e.message);
    fallback();
  }
}
start();
