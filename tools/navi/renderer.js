/* MIT. Packed positions are signed 0.01 mm offsets from each selection's CAD origin.
   GL state is rebuilt on demand. Picking uses one RGBA8 pixel and a separate depth buffer. */
async function createScene(canvas, payload, objects, changed) {
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, preserveDrawingBuffer: true });
  if (!gl || !globalThis.DecompressionStream) throw Error('3Dを利用できません');
  function decodeBase64(s) {
    if (typeof Uint8Array.fromBase64 === 'function') return Uint8Array.fromBase64(s);
    const text = atob(s),
      out = new Uint8Array(text.length);
    for (let i = 0; i < out.length; i++) out[i] = text.charCodeAt(i);
    return out;
  }
  const data = await new Response(
    new Blob([decodeBase64(payload)]).stream().pipeThrough(new DecompressionStream('gzip')),
  ).arrayBuffer();
  const program = gl.createProgram();
  function shader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
    gl.deleteShader(s);
  }
  shader(
    gl.VERTEX_SHADER,
    `#version 300 es
    precision highp float;
    layout(location=0) in vec3 position;
    layout(location=1) in vec3 normal;
    layout(location=2) in vec3 pigment;
    uniform mat3 spin;
    uniform vec3 shift;
    uniform vec4 camera;
    out vec3 n;
    out vec3 col;
    void main(){
      vec3 p=spin*(position*0.01+shift);
      gl_Position=vec4((p.xy-camera.xy)*camera.zw,-p.z/1800.0,1.0);
      n=spin*normal;col=pigment;
    }`,
  );
  shader(
    gl.FRAGMENT_SHADER,
    `#version 300 es
    precision highp float;
    in vec3 n;
    in vec3 col;
    uniform vec4 tint;
    uniform int pass;
    out vec4 color;
    void main(){
      if(pass>0){color=tint;return;}
      vec3 v=normalize(n); if(v.z<0.0)v=-v;
      vec3 sun=normalize(vec3(-0.53,0.83,0.68));
      vec3 key=normalize(vec3(0.63,0.3,0.51));
      float diffuse=0.52+0.51*max(dot(sun,v),0.)+0.18*max(dot(key,v),0.)+0.08*v.y;
      float gloss=pow(max(dot(v,normalize(sun+vec3(0.,0.,1.))),0.),22.)*.11;
      float rim=0.082*pow(1.-clamp(v.z,0.,1.),3.5);
      vec3 surface=mix(col,tint.rgb,tint.a);
      color=vec4(clamp(surface*diffuse+vec3(gloss+rim),0.,1.),1.);
    }`,
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const loc = {};
  for (const k of ['spin', 'shift', 'camera', 'tint', 'pass']) loc[k] = gl.getUniformLocation(program, k);
  for (const target of [gl.ARRAY_BUFFER, gl.ELEMENT_ARRAY_BUFFER]) {
    gl.bindBuffer(target, gl.createBuffer());
    gl.bufferData(target, data, gl.STATIC_DRAW);
  }
  for (let i = 0; i < 3; i++) gl.enableVertexAttribArray(i);
  gl.enable(gl.DEPTH_TEST);
  gl.disable(gl.DITHER);
  const fb = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  for (const [where, format] of [
    [gl.COLOR_ATTACHMENT0, gl.RGBA8],
    [gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT16],
  ]) {
    gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
    gl.renderbufferStorage(gl.RENDERBUFFER, format, 1, 1);
    gl.framebufferRenderbuffer(
      gl.FRAMEBUFFER,
      where,
      gl.RENDERBUFFER,
      gl.getParameter(gl.RENDERBUFFER_BINDING),
    );
  }
  if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE)
    throw Error('ピクセルの照合に失敗しました');
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  const index = new Map(objects.map((o, i) => [o.id, i + 1]));
  let visible = objects,
    active = null,
    related = new Set(),
    base = [2.47, 0.36],
    yaw = base[0],
    pitch = base[1],
    mag = 1,
    focus = null,
    dx = 0,
    dy = 0,
    raf = 0,
    last = null,
    expanded = 0,
    showThrough = true,
    onpick = () => {},
    offset = (o) => [0, 0, 0];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    add = (a, b) => a.map((v, i) => v + b[i]);
  const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
  const positions = (o) => (expanded === 0 ? [0, 0, 0] : offset(o).map((v) => v * expanded));
  function view() {
    const dpr = Math.min(devicePixelRatio || 1, 2),
      w = Math.max(1, Math.round(canvas.clientWidth * dpr)),
      h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    let c = Math.cos(yaw),
      s = Math.sin(yaw),
      cp = Math.cos(pitch),
      sp = Math.sin(pitch);
    const x = [c, s, 0],
      y = [-sp * s, sp * c, cp],
      z = [cp * s, -cp * c, sp];
    let left = Infinity,
      right = -Infinity,
      bottom = Infinity,
      top = -Infinity;
    const targets = focus || visible;
    for (const o of targets) {
      const move = positions(o);
      for (let j = 0; j < 8; j++) {
        const p = move.map((v, k) => v + ((j >> k) & 1 ? o.hi[k] : o.lo[k]));
        const u = dot(x, p),
          v = dot(y, p);
        left = Math.min(left, u);
        right = Math.max(right, u);
        bottom = Math.min(bottom, v);
        top = Math.max(top, v);
      }
    }
    const border = targets.length === 1 ? 0.68 : 0.86;
    const scale = border * mag * Math.min(w / Math.max(6, right - left), h / Math.max(6, top - bottom));
    const cx = (left + right) / 2 - (dx * dpr) / scale,
      cy = (top + bottom) / 2 + (dy * dpr) / scale;
    function project(p) {
      return [(w * 0.5 + scale * (dot(x, p) - cx)) / dpr, (h * 0.5 - scale * (dot(y, p) - cy)) / dpr];
    }
    return {
      w,
      h,
      dpr,
      x,
      y,
      z,
      cx,
      cy,
      scale,
      project,
      positions,
      turn: [x[0], y[0], z[0], x[1], y[1], z[1], x[2], y[2], z[2]],
    };
  }
  function drawPart(o, move) {
    const p = add(o.o, move);
    gl.uniform3fv(loc.shift, p);
    gl.vertexAttribPointer(0, 3, gl.SHORT, false, 12, o.offset);
    gl.vertexAttribPointer(1, 3, gl.BYTE, true, 12, o.offset + 6);
    gl.vertexAttribPointer(2, 3, gl.UNSIGNED_BYTE, true, 12, o.offset + 9);
    gl.drawElements(gl.TRIANGLES, o.count, gl.UNSIGNED_SHORT, o.offset + 12 * o.n);
  }
  // The screen projection of an axis-aligned box bounds the entire pickable surface.
  // Include quantization error and a full physical pixel before the depth test.
  function mayHit(o, v, point, move) {
    const [u, w] = v.project(add(o.o, move));
    const half = o.hi.map((x, i) => (x - o.lo[i]) * 0.5 + 0.01);
    const extent = (axis) =>
      1 / v.dpr +
      ((Math.abs(axis[0]) * half[0] + Math.abs(axis[1]) * half[1] + Math.abs(axis[2]) * half[2]) * v.scale) /
        v.dpr;
    return Math.abs(point[0] - u) <= extent(v.x) && Math.abs(point[1] - w) <= extent(v.y);
  }
  function paint(pick) {
    const v = view(),
      { w, h, dpr, cx, cy, scale } = v;
    gl.bindFramebuffer(gl.FRAMEBUFFER, pick ? fb : null);
    gl.viewport(0, 0, pick ? 1 : w, pick ? 1 : h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix3fv(loc.spin, false, v.turn);
    gl.uniform1i(loc.pass, pick ? 1 : 0);
    if (pick)
      gl.uniform4f(
        loc.camera,
        cx + (pick[0] * dpr - w / 2) / scale,
        cy - (pick[1] * dpr - h / 2) / scale,
        scale * 2,
        scale * 2,
      );
    else gl.uniform4f(loc.camera, cx, cy, (scale * 2) / w, (scale * 2) / h);
    for (const o of visible) {
      const move = positions(o);
      if (pick && !mayHit(o, v, pick, move)) continue;
      const id = index.get(o.id);
      if (pick) gl.uniform4f(loc.tint, (id & 255) / 255, (id >> 8) / 255, 0, 1);
      else if (o.kind === 'route' && active?.kind === 'route' && (o === active || related.has(o.id)))
        gl.uniform4f(loc.tint, 0.02, 0.8, 0.73, 1);
      else if (o === active && visible.length > 1) gl.uniform4f(loc.tint, 0.025, 0.79, 0.715, 0.99);
      else if (related.has(o.id)) gl.uniform4f(loc.tint, 0.33, 0.78, 0.81, 0.72);
      else if (o.kind === 'datum') gl.uniform4f(loc.tint, 0.78, 0.63, 0.91, 0.69);
      else gl.uniform4f(loc.tint, 0.56, 0.62, 0.66, active?.kind === 'route' ? 0.76 : related.size ? 0.43 : 0);
      drawPart(o, move);
    }
    if (pick) {
      const bytes = new Uint8Array(4);
      gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return objects[bytes[0] + bytes[1] * 256 - 1] || null;
    }
    if (active && showThrough && visible.length > 1 && visible.includes(active)) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform1i(loc.pass, 1);
      gl.uniform4f(loc.tint, 0.08, 0.98, 0.88, 0.36);
      gl.depthFunc(gl.GREATER);
      gl.depthMask(false);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);
      if (active.kind === 'route') {
        gl.uniform4f(loc.tint, 0.02, 0.98, 0.86, 0.8);
        for (const o of visible)
          if (o.kind === 'route' && (o === active || related.has(o.id))) drawPart(o, positions(o));
      } else drawPart(active, positions(active));
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
    }
    last = v;
    changed(v, visible, active, mag);
  }
  function render() {
    if (!raf)
      raf = requestAnimationFrame(() => {
        raf = 0;
        paint(null);
      });
  }
  function reset(angles = base) {
    [yaw, pitch] = angles;
    mag = 1;
    dx = dy = 0;
    focus = null;
    render();
  }
  function zoom(f, x = 0, y = 0) {
    const old = mag;
    mag = clamp(mag * f, 0.45, 28);
    dx = x - ((x - dx) * mag) / old;
    dy = y - ((y - dy) * mag) / old;
    render();
  }
  function orbit(x, y) {
    yaw -= x * 0.009;
    pitch = clamp(pitch + y * 0.009, -Math.PI * 0.5, Math.PI * 0.5);
    canvas.dispatchEvent(new Event('orbit'));
    render();
  }
  const pts = new Map();
  let down = null;
  const pos = (e) => [e.clientX, e.clientY],
    dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  canvas.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 && e.button !== 1 && e.button !== 2) return;
    pts.set(e.pointerId, pos(e));
    canvas.setPointerCapture(e.pointerId);
    down = pts.size === 1 && e.button === 0 && !e.shiftKey ? pos(e) : null;
    canvas.dataset.drag = 'true';
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!pts.has(e.pointerId)) return;
    const old = pts.get(e.pointerId),
      p = pos(e);
    if (down && dist(down, p) < 5) return;
    down = null;
    if (pts.size > 1) {
      const other = [...pts.entries()].find(([i]) => i !== e.pointerId)[1];
      dx += (p[0] - old[0]) * 0.5;
      dy += (p[1] - old[1]) * 0.5;
      zoom(clamp(dist(p, other) / Math.max(1, dist(old, other)), 0.7, 1.4));
    } else if (e.shiftKey || e.buttons === 2 || e.buttons === 4) {
      dx += p[0] - old[0];
      dy += p[1] - old[1];
      render();
    } else orbit(p[0] - old[0], p[1] - old[1]);
    pts.set(e.pointerId, p);
  });
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  const finish = (e) => {
    if (!pts.has(e.pointerId)) return;
    const click = e.type === 'pointerup' && pts.size === 1 && down && dist(down, pos(e)) < 5;
    pts.delete(e.pointerId);
    down = null;
    if (!pts.size) delete canvas.dataset.drag;
    if (click) {
      const r = canvas.getBoundingClientRect();
      const result = paint([e.clientX - r.left, e.clientY - r.top]);
      if (result) onpick(result);
    }
  };
  for (const k of ['pointerup', 'lostpointercapture', 'pointercancel']) canvas.addEventListener(k, finish);
  canvas.addEventListener(
    'wheel',
    (e) => {
      e.preventDefault();
      const r = canvas.getBoundingClientRect();
      zoom(
        Math.exp(-clamp(e.deltaY * (e.deltaMode ? 16 : 1), -200, 200) * 0.00195),
        e.clientX - r.left - r.width / 2,
        e.clientY - r.top - r.height / 2,
      );
    },
    { passive: false },
  );
  canvas.addEventListener('keydown', (e) => {
    if (e.key.startsWith('Arrow')) {
      e.preventDefault();
      orbit(
        e.key === 'ArrowRight' ? 15 : e.key === 'ArrowLeft' ? -15 : 0,
        e.key === 'ArrowUp' ? 15 : e.key === 'ArrowDown' ? -15 : 0,
      );
    } else if (e.key === 'Home') {
      e.preventDefault();
      reset();
      canvas.dispatchEvent(new Event('viewhome'));
    } else if (e.key === '+' || e.key === '=') zoom(1.3);
    else if (e.key === '-') zoom(1 / 1.3);
  });
  new ResizeObserver(render).observe(canvas);
  return {
    render,
    zoom,
    reset,
    orbit,
    onSelect(fn) {
      onpick = fn;
    },
    set(group, selection, others, angles, fit = true) {
      visible = group;
      active = selection;
      related = new Set(others);
      if (angles) base = angles;
      if (fit) reset();
      else render();
    },
    spread(value, fn) {
      expanded = value;
      offset = fn;
      render();
    },
    focus(o) {
      focus = o.kind === 'route'
        ? visible.filter((v) => v === o || (v.kind === 'route' && related.has(v.id)))
        : [o];
      mag = 1;
      dx = dy = 0;
      render();
    },
    select(o) {
      active = o;
      render();
    },
    seeThrough(v) {
      showThrough = v;
      render();
    },
    center(o) {
      return last?.project(add(o.o, positions(o)));
    },
  };
}
