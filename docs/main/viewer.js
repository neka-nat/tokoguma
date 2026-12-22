(async function () {
  const el = (id) => document.getElementById(id),
    c = el("cad"),
    standby = el("poster"),
    angle = el("scale");
  let gl = c.getContext("webgl2", {
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
  });
  const controls = Array.from(
    document.querySelectorAll("#figure button,#figure input"),
  );
  const fail = () => {
    c.style.display = "none";
    standby.hidden = false;
    el("cadhint").textContent =
      "分解図を表示しています。回転には同梱の3DデータとWebGL 2、gzip展開に対応したブラウザーが必要です。";
    controls.forEach((q) => (q.disabled = true));
  };
  if (!gl || !window.tokogumaBody || !("DecompressionStream" in window)) {
    fail();
    return;
  }
  try {
    const stream = new Blob([
      Uint8Array.from(atob(window.tokogumaBody.data), (v) => v.charCodeAt(0)),
    ])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    const buf = await new Response(stream).arrayBuffer();
    const model = window.tokogumaBody.groups;
    const mk = (kind, code) => {
      let s = gl.createShader(kind);
      gl.shaderSource(s, code);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
        throw Error(gl.getShaderInfoLog(s));
      return s;
    };
    const program = gl.createProgram();
    gl.attachShader(
      program,
      mk(
        gl.VERTEX_SHADER,
        `#version 300 es
 precision highp float;
 layout(location=0) in vec3 pos;
 layout(location=1) in vec3 normal;
 layout(location=2) in vec3 pigment;
 uniform mat3 turn;
 uniform vec3 delta;
 uniform vec4 camera;
 out vec3 n;
 out vec3 tone;
 void main(){
 vec3 p=turn*(pos*0.01+delta);
 gl_Position=vec4((p.xy-camera.xy)*camera.zw,-p.z/1600.,1.);
 n=turn*normal; tone=pigment;
 }`,
      ),
    );
    gl.attachShader(
      program,
      mk(
        gl.FRAGMENT_SHADER,
        `#version 300 es
 precision highp float;
 in vec3 n;
 in vec3 tone;
 out vec4 color;
 void main(){
 vec3 N=normalize(n);
 vec3 L=normalize(vec3(-0.51,0.84,0.52));
 vec3 R=normalize(vec3(0.47,0.42,0.78));
 float light=0.58+0.44*max(0.,dot(N,L))+0.15*max(0.,dot(N,R))+0.06*N.y;
 float rim=pow(1.0-max(0.,N.z),3.)*0.035;
 float spec=0.10*pow(max(0.,dot(N,normalize(L+vec3(0.,0.,1.)))),16.);
 color=vec4(clamp(tone*light+vec3(rim+spec),0.,1.),1.);
 }`,
      ),
    );
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS))
      throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.enable(gl.DEPTH_TEST);
    const uniforms = Object.fromEntries(
      ["turn", "delta", "camera"].map((k) => [
        k,
        gl.getUniformLocation(program, k),
      ]),
    );
    const vb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vb);
    gl.bufferData(gl.ARRAY_BUFFER, buf, gl.STATIC_DRAW);
    const ib = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, buf, gl.STATIC_DRAW);
    for (let j = 0; j < 3; j++) gl.enableVertexAttribArray(j);
    gl.clearColor(0.93, 0.941, 0.944, 1);
    const printed = ["front_body", "rear_body", "deck", "battery_tray"],
      core = printed.concat([
        "beam",
        "nuts",
        "frontFix",
        "rearFix",
        "upperBolt",
        "lowerBolt",
        "rightBolt",
        "leftBolt",
        "insertR",
        "insertF",
        "deckSeat",
      ]);
    let mode = "frame",
      d = 0.9,
      yaw = 0.32,
      elev = 0.39,
      mag = 1,
      raf = 0;
    const content = {
      frame:
        "橙は20角材4本。中央の上下各2か所で、前後の段を重ねて固定します。脚・配線・基板類は省略しています。",
      only: "造形するのは青灰色の共通ボディ2個、緑の制御デッキ、紺の電池トレーです。片方のボディを水平に180°回します。",
      all: "電池と電装を含む胴体です。脚と配線は省略しています。部品の移動量は見やすさを優先した説明図です。",
      center:
        "中央締結部の拡大です。上下の溝に先入れナットを1個ずつ入れ、厚さ3 mmの重ね部2枚を1本のねじで留めます。",
    };
    function offset(k) {
      const full = mode === "all",
        u = full ? 68 : 112;
      const left = k.startsWith("front") || k === "insertF",
        right = k.startsWith("rear") || k === "insertR";
      if (left || right)
        return [(left ? 1 : -1) * d * (k.endsWith("Fix") ? 173 : 142), 0, 0];
      let z =
        {
          deck: u,
          deckSeat: u,
          devices: u,
          upperBolt: 25,
          lowerBolt: -25,
          power: 0,
          battery_tray: full ? -108 : -55,
          columns: 136,
          electronics: 136,
          battery: -67,
          straps: -67,
          radiator: 198,
          side: 251,
          lid: 288,
        }[k] || 0;
      if (k === "leftBolt" || k === "rightBolt")
        return [0, (k === "rightBolt" ? -1 : 1) * d * 49, u * d];
      return [0, 0, z * d];
    }
    const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    function draw() {
      raf = 0;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(1, Math.round(c.clientWidth * ratio)),
        h = Math.max(1, Math.round(c.clientHeight * ratio));
      if (c.width !== w || c.height !== h) {
        c.width = w;
        c.height = h;
      }
      gl.viewport(0, 0, w, h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const sn = Math.sin(yaw),
        cs = Math.cos(yaw),
        se = Math.sin(elev),
        ce = Math.cos(elev);
      const xAxis = [cs, sn, 0],
        yAxis = [-se * sn, se * cs, ce],
        zAxis = [ce * sn, -ce * cs, se];
      gl.uniformMatrix3fv(uniforms.turn, false, [
        cs,
        -se * sn,
        ce * sn,
        sn,
        se * cs,
        -ce * cs,
        0,
        ce,
        se,
      ]);
      const elements =
        mode === "all"
          ? Object.keys(model)
          : mode === "only"
            ? printed
            : mode === "center"
              ? [
                  "front_body",
                  "rear_body",
                  "beam",
                  "upperBolt",
                  "lowerBolt",
                  "nuts",
                ]
              : core;
      let xlo = 1e5,
        xhi = -1e5,
        ylo = 1e5,
        yhi = -1e5;
      for (const key of elements) {
        const m = model[key],
          delta = offset(key);
        for (let i = 0; i < 8; i++) {
          let p = delta.map((a, j) => a + ((i >> j) & 1 ? m.hi[j] : m.lo[j]));
          const x = dot(xAxis, p),
            y = dot(yAxis, p);
          xlo = Math.min(xlo, x);
          xhi = Math.max(xhi, x);
          ylo = Math.min(ylo, y);
          yhi = Math.max(yhi, y);
        }
      }
      let scale = 0.93 * mag * Math.min(w / (xhi - xlo), h / (yhi - ylo)),
        centerX = (xhi + xlo) * 0.5,
        centerY = (yhi + ylo) * 0.5;
      if (mode === "center") {
        const focus = [0, -67.5, 54];
        centerX = dot(xAxis, focus);
        centerY = dot(yAxis, focus);
        scale = mag * Math.min(w / (123 + d * 305), h / (98 + d * 145));
      }
      gl.uniform4f(
        uniforms.camera,
        centerX,
        centerY,
        (2 * scale) / w,
        (2 * scale) / h,
      );
      for (const key of elements) {
        const m = model[key],
          b = m.base;
        gl.uniform3fv(uniforms.delta, offset(key));
        gl.vertexAttribPointer(0, 3, gl.SHORT, false, 12, b);
        gl.vertexAttribPointer(1, 3, gl.BYTE, true, 12, b + 6);
        gl.vertexAttribPointer(2, 3, gl.UNSIGNED_BYTE, true, 12, b + 9);
        gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, b + m.n * 12);
      }
    }
    const render = () => {
      if (!raf) raf = requestAnimationFrame(draw);
    };
    function setDistance(x) {
      d = Math.max(0, Math.min(1, x));
      angle.value = Math.round(100 * d);
      el("percent").textContent = angle.value + "%";
      render();
    }
    function select(key) {
      mode = key;
      mag = 1;
      yaw = key === "center" ? 2.67 : key === "all" ? 0.39 : 0.32;
      elev = key === "center" ? 0.91 : key === "all" ? 0.29 : 0.28;
      setDistance(key === "all" ? 0 : key === "center" ? 0.22 : 0.9);
      for (let node of document.querySelectorAll("[data-mode]"))
        node.setAttribute("aria-pressed", node.dataset.mode === mode);
      el("summary").textContent = content[mode];
    }
    angle.addEventListener("input", () => setDistance(+angle.value / 100));
    for (const b of document.querySelectorAll("[data-mode]"))
      b.addEventListener("click", () => select(b.dataset.mode));
    el("resetview").onclick = () => select(mode);
    const zoom = (s) => {
      mag = Math.min(4, Math.max(0.65, mag * s));
      render();
    };
    el("zoomIn").onclick = () => zoom(1.18);
    el("zoomOut").onclick = () => zoom(1 / 1.18);
    let pts = new Map();
    function rotate(dx, dy) {
      yaw -= dx * 0.009;
      elev = Math.max(-1.55, Math.min(1.55, elev + dy * 0.009));
      render();
    }
    c.addEventListener("pointerdown", (e) => {
      c.setPointerCapture(e.pointerId);
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      c.classList.add("drag");
    });
    c.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId)) return;
      const point = [e.clientX, e.clientY],
        last = pts.get(e.pointerId);
      if (pts.size === 1) rotate(point[0] - last[0], point[1] - last[1]);
      if (pts.size === 2) {
        const [p] = [...pts.entries()]
          .filter(([id]) => id !== e.pointerId)
          .map(([, p]) => p);
        const length = (q) => Math.max(5, Math.hypot(q[0] - p[0], q[1] - p[1]));
        zoom(length(point) / length(last));
      }
      pts.set(e.pointerId, point);
    });
    const end = (e) => {
      pts.delete(e.pointerId);
      if (!pts.size) c.classList.remove("drag");
    };
    for (const evt of ["pointerup", "pointercancel", "lostpointercapture"])
      c.addEventListener(evt, end);
    c.addEventListener(
      "wheel",
      (e) => {
        if (!e.ctrlKey && document.activeElement !== c) return;
        e.preventDefault();
        zoom(Math.exp(-e.deltaY * 0.001));
      },
      { passive: false },
    );
    c.addEventListener("keydown", (e) => {
      const dir = {
        ArrowLeft: [15, 0],
        ArrowRight: [-15, 0],
        ArrowUp: [0, 15],
        ArrowDown: [0, -15],
      }[e.key];
      if (dir) {
        rotate(...dir);
        e.preventDefault();
      }
    });
    c.addEventListener("webglcontextlost", () => fail());
    new ResizeObserver(render).observe(c);
    select("frame");
    draw();
    if (gl.getError() !== gl.NO_ERROR) throw Error("WebGL unavailable");
    standby.hidden = true;
    c.setAttribute("data-ready", "1");
  } catch (e) {
    console.warn(e);
    fail();
  }
})();
