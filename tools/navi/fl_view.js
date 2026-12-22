// Shared CAD renderer receives either a coherent installed subset, or one fixture at a time.
let active = parts.get('FL/rod/stud'),
  engine = null,
  unavailable = false;
let look = 'cad',
  scope = 'all',
  angle = 'iso',
  reverse = false,
  requested = [],
  defaultPick = active.id;
const sides = { top: [0, Math.PI / 2], front: [Math.PI / 2, 0], side: [Math.PI, 0] };
const gauges = { M02: 'hfe', M03: 'shoe', M04: 'crank', M05: 'stud', M06: 'shims', M07: 'pad' };
function pinSet(site) {
  const isH = site.startsWith('HFE');
  const refs = isH ? ['FL/HFE_shoe', 'FL/HFE_M4'] : ['FL/crank', 'FL/KFE_M4'];
  return [...refs, ...leg.filter((o) => o.pin?.site.startsWith(site.slice(0, 3))).map((o) => o.id)];
}
function taskContext() {
  const { page, sub } = state;
  if (page === 'inspect' && sub === 'M02') return { pick: 'FL/HFE_pin1', ids: pinSet('HFE1'), burst: 69 };
  const group = groups.get(page);
  let t = group ? taskBy.get(sub) : null;
  if (page === 'inspect') t = taskBy.get(gauges[sub]);
  if (t)
    return {
      pick: t.pick,
      ids: t.group,
      burst: {
        hip: 28,
        shoe: 40,
        hfe: 45,
        fin: 37,
        kfe: 42,
        crank: 40,
        stud: 42,
        eye: 40,
        close: 40,
        bush: 44,
        lever: 40,
        pad: 58,
        bearings: 52,
        shims: 64,
        axle: 53,
      }[t.id],
    };
  if (page === 'inspect') return { pick: tests.get(sub).pick, ids: ['J04'] };
  if (page === 'print' || page === 'trial') {
    const el = prints.get(sub);
    return { pick: el.bed, ids: [el.bed] };
  }
  if (page === 'metal') {
    const k = metals.get(sub).pick;
    return { pick: k, ids: [k] };
  }
  if (page === 'stock' && supplies.has(sub)) {
    const item = supplies.get(sub);
    return { pick: item.picks[0], ids: item.picks };
  }
  return { pick: 'FL/rod/stud', ids: [] };
}
function viewPosition(o) {
  const k = o.id.slice(3),
    dy = {
      yoke_in: -78,
      M_HAA: -78,
      HAA_case_M3: -78,
      M_HFE: -48,
      HFE_case_M3: -35,
      HFE_M4: -25,
      HFE_shoe: -15,
      thigh: 0,
      HFE_M3: 17,
      yoke_out: 85,
      KFE_fin: 115,
      M_KFE: 147,
      KFE_case_M3: 126,
      bridge: 120,
      crank: 59,
      KFE_M4: 42,
      crank_pin: -15,
      crank_spacer: 33,
      lever_pin: -15,
      lever_spacer: 33,
      lever_bush: 75,
      shank: 40,
      shim_inner: -33,
      '608_0': -16,
      collar: 0,
      '608_1': 16,
      shim_outer_05: 28,
      shim_outer_10: 38,
      axle: -78,
      nut_washer: 64,
      knee_nut: 79,
    };
  if (o.pin) return [0, o.pin.site.startsWith('HFE') ? -38 : 75, 0];
  if (state.page === 'inspect' && state.sub === 'M02' && scope === 'task') {
    if (k === 'HFE_M4') return [0, 8, 0];
    if (k === 'KFE_M4') return [0, 6, 0];
    if (k === 'crank') return [0, 42, 0];
  }
  if (k.startsWith('rod/')) {
    const r = { 'rod/PHS6_A': 41, 'rod/PHS6_B': -41, 'rod/jam_A': 15, 'rod/jam_B': -15 }[k] || 0;
    const s = state.sub === 'stud' || state.sub === 'M05' ? 1 : 0;
    return [0.5084 * r * s, 18, 0.8611 * r * s];
  }
  if (k.startsWith('foot/')) {
    const d = { 'foot/rubber': 59, 'foot/seat_3mm': 33, 'foot/M6_insert_nominal': 14 }[k];
    return [0.5084 * d, 40, -0.8611 * d];
  }
  return [k === 'HAA_case_M3' ? -43 : k === 'M_HAA' ? -19 : 0, dy[k] || 0, 0];
}
const asInstalled = (id) => prints.get(id.replace(/^bed\//, ''))?.pick || id;
const mounted = (id) => id.startsWith('FL/');
const tinyScreen = () => matchMedia('(max-width:760px)').matches;
function taskDiagram() {
  const page = state.page,
    sub = state.sub;
  let g = groups.get(page);
  const p =
    page === 'print' || page === 'trial'
      ? prints.get(sub)
      : !mounted(active.id)
        ? prints.get(active.lines[0])
        : null;
  if (p)
    return {
      url: p.thumb,
      title: p.title + '　プレート ' + numbered(p.job.plate),
      plate: true,
      ref: file('project', 'A1 mini 6面'),
    };
  if (page === 'inspect' && sub === 'M06') return stackGraphic();
  if (page === 'inspect' && sub === 'M02') g = groups.get(active.step === 'outer' ? 'outer' : 'inner');
  if (!g && page === 'inspect' && gauges[sub]) g = taskRoute(gauges[sub]);
  if (!g && active.id === 'J02') g = groups.get('rod');
  if (!g && page !== 'start' && page !== 'summary') g = groups.get(active.step);
  const num = g ? g.number + 1 : 1;
  return {
    url: D.links['diagram' + num],
    title: (g ? g.title : '左前脚の全体') + '　組立図 ' + num,
    ref: pdf('leg-assembly', num, '組立図 PDF'),
  };
}
function stackGraphic() {
  return {
    url: D.links.stack,
    title: '膝軸とロッドの積層',
    ref: frag(D.links.stack, '元の図を開く', 'open'),
  };
}
function bigImage(stack = false) {
  const graph = stack ? stackGraphic() : taskDiagram();
  openSheet(
    graph.title,
    filesRow(hit('data-act="zoom-drawing"', '図を拡大', 'plain outlined', 'zoom'), graph.ref) +
      `<div id="zoomPane" tabindex="0"><img src="${esc(graph.url)}" alt="${esc(graph.title)}"></div>`,
    'drawing',
  );
}
function buildPickList() {
  const items = (ls) => ls.map((o) => `<option value="${esc(o.id)}">${esc(o.title)}</option>`).join('');
  $('pick').innerHTML =
    D.steps
      .map((g) => `<optgroup label="${esc(g.title)}">${items(leg.filter((o) => o.step === g.id))}</optgroup>`)
      .join('') +
    `<optgroup label="試験片・治具">${items(D.objects.filter((o) => o.id.startsWith('J')))}</optgroup>` +
    `<optgroup label="造形時の向き">${items(D.objects.filter((o) => o.id.startsWith('bed/')))}</optgroup>`;
}
function pressedChips() {
  $$('[data-item]').forEach((el) => selectOn(el, el.dataset.item === active.id));
}
function prepareView(id = '') {
  const ctx = taskContext();
  defaultPick = state.page === 'inspect' ? tests.get(state.sub).pick : ctx.pick;
  requested = ctx.ids.map((k) => parts.get(k));
  active = parts.get(id) || parts.get(defaultPick);
  if (state.page === 'inspect' && state.sub === 'M02' && active.pin) {
    requested = pinSet(active.pin.site).map((i) => parts.get(i));
    defaultPick = active.id;
  }
  $('spread').value = ctx.burst || 0;
  scope = requested.includes(active) ? 'task' : mounted(active.id) ? 'all' : 'solo';
  if (state.page === 'stock' && mounted(active.id)) scope = 'all';
  if (scope === 'all') $('spread').value = 0;
  angle = 'iso';
  reverse = false;
  drawScene(true);
}
function selectedScope(type) {
  if (type === 'all') {
    const k = asInstalled(active.id);
    active = parts.get(mounted(k) ? k : 'FL/rod/stud');
  } else if (type === 'task' && !requested.includes(active)) active = parts.get(defaultPick);
  scope = type;
  angle = 'iso';
  reverse = false;
  drawScene(true);
}
function choosePart(id, center = false) {
  if (!parts.has(id)) return;
  const previous = scope,
    old = active;
  active = parts.get(id);
  if (state.page === 'inspect' && state.sub === 'M02' && active.pin) {
    if (!requested.includes(active) || scope !== 'task') $('spread').value = 69;
    requested = pinSet(active.pin.site).map((i) => parts.get(i));
    defaultPick = id;
    if (center) scope = 'task';
  }
  if (scope === 'task' && !requested.includes(active)) scope = mounted(id) ? 'all' : 'solo';
  if (!mounted(id)) scope = 'solo';
  if (scope === 'solo' && mounted(id) && !mounted(old.id))
    scope = requested.includes(active) ? 'task' : 'all';
  if (!unavailable) look = 'cad';
  const reset = center || previous !== scope || scope === 'solo';
  if (reset) {
    angle = 'iso';
    reverse = false;
  }
  drawScene(reset);
  if (state.page === 'inspect' && state.sub === 'M02' && active.pin && center && !tinyScreen()) {
    const head = $('paper').querySelector('[data-place="' + active.pin.site + '"]');
    if (head) head.scrollIntoView({ block: 'nearest', behavior: 'instant' });
  }
  writeHash(false);
}
function turnTo() {
  let iso = scope === 'all' ? [2.76, 0.2] : [2.22, 0.27];
  if (scope === 'solo' || (scope === 'task' && requested.length === 1))
    iso = active.kind === 'fixture' ? [active.id === 'J02' ? 0.17 : 0.32, 1.09] : [2.64, 0.4];
  else if (scope === 'task' && ['shims', 'axle', 'bearings', 'M06'].includes(state.sub)) iso = [1.95, 0.28];
  else if (scope === 'task' && ['stud', 'M05'].includes(state.sub)) iso = [2.86, 0.16];
  if (scope === 'task' && state.page === 'inspect' && state.sub === 'M02')
    iso = requested.some((o) => o.id === 'FL/HFE_shoe') ? [0.55, 0.22] : [2.6, 0.22];
  const a = sides[angle] || iso;
  return reverse ? [a[0] + Math.PI, -a[1]] : a;
}
function changed(v, visible, o) {
  const tag = $('tag'),
    line = $('leader');
  const w = v.w / v.dpr,
    h = v.h / v.dpr;
  const [x, y] = v.project(o.o.map((n, i) => n + v.positions(o)[i]));
  const ok = look === 'cad' && visible.length > 1 && x > 0 && y > 0 && x < w && y < h;
  tag.hidden = !ok;
  line.style.display = ok ? 'block' : 'none';
  if (ok) {
    tag.querySelector('span').textContent = o.title;
    tag.setAttribute('aria-label', o.title + 'を拡大');
    const tw = tag.offsetWidth,
      th = tag.offsetHeight;
    const gap = Math.min(85, w * 0.14);
    const side = x + tw + gap < w - 8 ? 1 : -1;
    const tx = Math.max(6, Math.min(w - tw - 6, x + side * gap - (side === 1 ? 0 : tw)));
    const ty = Math.min(h - th - 48, Math.max(33, y + (y > 100 ? -61 : 52) - th / 2));
    tag.style.left = tx + 'px';
    tag.style.top = ty + 'px';
    const xx = tx + (side === 1 ? 2 : tw - 2),
      yy = ty + th / 2,
      dot = line.querySelector('circle');
    dot.setAttribute('cx', x);
    dot.setAttribute('cy', y);
    line.querySelector('path').setAttribute('d', `M${x} ${y} L${xx - side * 12} ${yy} H${xx}`);
  }
  const tones = ['#bd4b31', '#178473', '#276fb0'];
  $('axes').innerHTML = v.z
    .map((z, i) => ({ z, i }))
    .sort((a, b) => a.z - b.z)
    .map(({ i }) => {
      const x = 41 + v.x[i] * 23,
        y = 41 - v.y[i] * 23;
      return `<path d="M41 41L${x} ${y}" stroke="${tones[i]}" stroke-width="1.8"/><circle cx="${x}" cy="${y}" r="2.6" fill="${tones[i]}"/><text x="${41 + v.x[i] * 34}" y="${45 - v.y[i] * 34}" fill="${tones[i]}" text-anchor="middle">${'XYZ'[i]}</text>`;
    })
    .join('');
}
function showAngles() {
  $$('[data-angle]').forEach((el) => selectOn(el, angle === el.dataset.angle && !reverse));
}
function drawScene(fit = false) {
  const cad = look === 'cad';
  if (scope === 'task' && !requested.length) scope = mounted(active.id) ? 'all' : 'solo';
  const visible = scope === 'task' ? requested : scope === 'solo' ? [active] : leg;
  const diagram = taskDiagram(),
    type = diagram.plate ? '造形面' : '組立図';
  const ex = cad && visible.length > 1 ? +$('spread').value : 0;
  $('pick').value = active.id;
  $('selectLabel').textContent = !mounted(active.id)
    ? active.id.startsWith('bed/')
      ? '造形時の向き'
      : '試験片・治具'
    : '選択中　/　' + navNames.get(active.step);
  $$('[data-scope]').forEach((b) => {
    b.disabled = b.dataset.scope === 'task' && !requested.length;
    selectOn(b, b.dataset.scope === scope);
  });
  $$('[data-look]').forEach((b) => {
    if (b.dataset.look === 'cad') b.disabled = unavailable;
    else b.textContent = type;
    selectOn(b, b.dataset.look === look);
  });
  $('scene').classList.toggle('asImage', !cad);
  $('angles').hidden = $('camera').hidden = $('modes').hidden = $('cad').hidden = !cad;
  $('drawing').hidden = $('bigDiagram').hidden = cad;
  $('spread').disabled = visible.length < 2;
  $('amount').value = ex + '%';
  $('sceneLabel').textContent =
    scope === 'task' ? navNames.get(state.page) : scope === 'all' ? 'FL  /  左前脚' : '単独表示';
  if (active.pin) $('sceneLabel').textContent = active.pin.site + '  /  ' + pinCoordinate(active.pin);
  const hint = $('viewHint');
  if (cad) {
    hint.textContent = ex
      ? '説明用の分解図です。寸法や取付軌道は表していません。'
      : active.id.startsWith('bed/') || ['J03', 'J04'].includes(active.id)
        ? '単品STLの造形方向です。上面から配置を確認できます。'
        : active.id === 'J02'
          ? '治具の板のみ。ピン2本は別途用意します。'
          : visible.length === 1
            ? 'ドラッグで回転　ホイールやピンチで拡大'
            : '部品を押すと詳細を表示　ドラッグで回転';
  } else {
    $('tag').hidden = true;
    $('leader').style.display = 'none';
    $('figure').src = diagram.url;
    $('figure').alt = diagram.title;
    hint.textContent = (unavailable ? '3D非対応　/　' : '') + diagram.title;
  }
  showAngles();
  pressedChips();
  if (!cad || !engine) return;
  engine.spread(ex / 100, viewPosition);
  engine.set(
    visible,
    active,
    scope === 'all' ? requested.filter((o) => mounted(o.id) && o !== active).map((o) => o.id) : [],
    turnTo(),
    fit,
  );
}
function noCad() {
  engine = null;
  unavailable = true;
  look = 'figure';
  $('loading').hidden = true;
  drawScene(true);
}
async function launchView() {
  $('leader').removeAttribute('hidden');
  $('leader').style.display = 'none';
  const canvas = $('cad');
  canvas.addEventListener('orbit', () => {
    angle = '';
    reverse = false;
    showAngles();
  });
  canvas.addEventListener('viewhome', () => {
    angle = 'iso';
    reverse = false;
    drawScene(true);
  });
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    noCad();
  });
  canvas.addEventListener('webglcontextrestored', () =>
    notify('3Dの再開は記録を保存してから再読込してください。'),
  );
  try {
    engine = await createScene(canvas, $('mesh').textContent, D.objects, changed);
    engine.onSelect((o) => {
      choosePart(o.id);
      showPart(o.id);
    });
    $('loading').hidden = true;
    drawScene(true);
  } catch (e) {
    noCad();
  }
}
