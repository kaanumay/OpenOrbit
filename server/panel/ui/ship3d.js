/* OpenOrbit panel — 3D ships (ship_models.py, /api/ship3d, /game_models/). The meshes and textures are the client's own, dumped by the plugin
   (plugin/ShipModels.cs) in the panel's "Prepare the game images" start; lib_ships.xml says which mesh and textures a ship or a design uses.
   shipStage(): the Save editor's hangar scene (and the P.E.T. tab's: the P.E.T.'s model of its level, pet-basic-<level>). The ship turns slowly on its vertical axis like a globe, over the hangar pad, in the look it wears
   (the design's own mesh and textures); a small switch shows it without the design. The 2D picture stays until the model is loaded and when
   there is no model (no dump yet, NPC hulls, no WebGL 2). One canvas is kept for the whole page: the editor rebuilds its DOM on every action and
   the canvas is moved into the new scene, so the GPU buffers and textures are loaded once.
   ship3dOpen(): the same viewer in a window (in-game Hangar page), with drag and zoom.
   Plain WebGL2, no library. Lighting in linear space with a fixed rig (warm key light, cool fill, sky/ground ambient) while the ship turns under
   it, so highlights run over the hull; the glow texture is an emission mask (lit windows, engines, design stripes), a cool fresnel edge, the
   design's rim light (lib_ships.xml <rimLight>: Legend's gold edge, Inferno's red), filmic tone mapping. */
'use strict';

Object.assign(ICONS, { cube: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>' });

const S3D_VS = `#version 300 es
in vec3 aPos; in vec3 aNor; in vec2 aUv;
uniform mat4 uView, uProj; uniform vec3 uCenter; uniform float uScale, uYaw, uLift;
out vec3 vNor; out vec2 vUv; out vec3 vPos;
void main() {
  vec3 p = (aPos - uCenter) * uScale; p.x = -p.x;            // Unity is left-handed: mirror x so the ship is not shown flipped
  vec3 n = aNor; n.x = -n.x;
  float c = cos(uYaw), s = sin(uYaw);
  mat3 r = mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c);      // the ship turns on its vertical axis
  vec3 w = r * p + vec3(0.0, uLift, 0.0);
  vNor = r * n; vUv = aUv; vPos = w;
  gl_Position = uProj * uView * vec4(w, 1.0);
}`;
const S3D_FS = `#version 300 es
precision highp float;
in vec3 vNor; in vec2 vUv; in vec3 vPos;
uniform sampler2D uDiffuse, uGlow; uniform bool uHasDiffuse, uHasGlow;
uniform vec3 uEye, uRim, uEdge; uniform float uRimStrength, uRimPower, uFade;
out vec4 color;
vec3 lin(vec3 c) { return pow(c, vec3(2.2)); }
vec3 aces(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
void main() {
  vec3 n = normalize(vNor), v = normalize(uEye - vPos);
  if (dot(n, v) < 0.0) n = -n;                                  // two-sided: some hulls have open or flipped faces
  vec3 albedo = uHasDiffuse ? lin(texture(uDiffuse, vUv).rgb) : vec3(0.3, 0.33, 0.38);
  vec3 key = normalize(vec3(-0.5, 0.85, 0.45)), fill = normalize(vec3(0.7, 0.25, -0.6));
  float nk = max(dot(n, key), 0.0), nf = max(dot(n, fill), 0.0), nv = max(dot(n, v), 0.0);
  vec3 ambient = mix(vec3(0.05, 0.045, 0.04), vec3(0.16, 0.2, 0.28), n.y * 0.5 + 0.5);
  vec3 c = albedo * (ambient + vec3(1.0, 0.95, 0.88) * nk * 1.9 + vec3(0.35, 0.55, 0.85) * nf * 0.55);
  float lum = dot(albedo, vec3(0.3, 0.55, 0.15));
  c += vec3(1.0, 0.96, 0.9) * pow(max(dot(n, normalize(key + v)), 0.0), 40.0) * (0.25 + lum * 1.6);   // brighter panels shine more
  if (uHasGlow) c += albedo * lin(texture(uGlow, vUv).rgb) * 5.0;  // emission mask: the lit parts shine in their own colour
  float fr = pow(1.0 - nv, 3.0);
  c += uEdge * fr * 0.35;
  if (uRimStrength > 0.0) c += lin(uRim) * min(uRimStrength, 3.0) * 0.35 * pow(1.0 - nv, max(uRimPower, 0.5));
  c = pow(aces(c * 1.15), vec3(1.0 / 2.2));
  color = vec4(c * uFade, uFade);
}`;

// lib_ships.xml colour "0xFFD135" -> [r, g, b] 0..1
const s3dColor = c => { const n = parseInt(String(c || '').replace(/^0x|^#/i, ''), 16); return isNaN(n) ? [0, 0, 0] : [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; };

function s3dMat(out, a, b) {      // out = a * b (column-major 4x4)
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
    let x = 0;
    for (let k = 0; k < 4; k++) x += a[k * 4 + j] * b[i * 4 + k];
    out[i * 4 + j] = x;
  }
  return out;
}
function s3dPerspective(fov, aspect, near, far) {
  const f = 1 / Math.tan(fov / 2), r = 1 / (near - far);
  return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * r, -1, 0, 0, 2 * far * near * r, 0]);
}
// camera looking at the origin from above-front: pitch above the horizon, dist away; also its position (for the specular and fresnel terms)
function s3dCamera(pitch, dist) {
  const cp = Math.cos(pitch), sp = Math.sin(pitch);
  const rx = new Float32Array([1, 0, 0, 0, 0, cp, sp, 0, 0, -sp, cp, 0, 0, 0, 0, 1]);
  const t = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, -dist, 1]);
  return { view: s3dMat(new Float32Array(16), t, rx), eye: [0, dist * sp, dist * cp] };
}

// a WebGL2 viewer on the canvas. opts.zoom: wheel zoom (the window; not inline, where the wheel scrolls the page); opts.pitch: camera height
// angle; opts.fit: framing margin (1: the turning hull touches the edges).
// set(model) shows one /api/ship3d model (fades it in); key() is the shown model; wake() restarts drawing after the canvas was moved;
// stop() ends it and frees the context. Drawing pauses by itself while the canvas is out of the page.
function s3dViewer(canvas, opts = {}) {
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: true, premultipliedAlpha: true });
  if (!gl) return null;
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, S3D_VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, S3D_FS)); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
  const U = n => gl.getUniformLocation(prog, n);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cam = { yaw: -0.6, pitch: opts.pitch ?? 0.62, zoom: 1, spin: 0.32, held: 0 }, meshes = new Map(), textures = new Map();
  let cur = null, asked = 0, raf = 0, last = 0, live = true, shownAt = 0, edge = [0.35, 0.65, 1];

  const mesh = async m => {
    if (meshes.has(m.bin)) return meshes.get(m.bin);
    const r = await fetch('/game_models/' + m.bin);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const buf = await r.arrayBuffer(), n = m.vertices;
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    [['aPos', 3, 0], ['aNor', 3, n * 12], ['aUv', 2, n * 24]].forEach(([name, size, off]) => {
      const b = gl.createBuffer(), loc = gl.getAttribLocation(prog, name);
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(buf, off, n * size), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
    });
    const ib = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(buf, n * 32, m.indices), gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    const out = { vao, count: m.indices };
    meshes.set(m.bin, out);
    return out;
  };
  const texture = name => {
    if (!name) return Promise.resolve(null);
    if (textures.has(name)) return textures.get(name);
    const p = new Promise(res => {
      const img = new Image();
      img.onload = () => {
        if (!live) return res(null);
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);              // Unity's uv origin is the bottom left
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        const af = gl.getExtension('EXT_texture_filter_anisotropic');
        if (af) gl.texParameterf(gl.TEXTURE_2D, af.TEXTURE_MAX_ANISOTROPY_EXT, 8);
        res(t);
      };
      img.onerror = () => res(null);
      img.src = '/game_models/' + name;
    });
    textures.set(name, p);
    return p;
  };

  function frame(now) {
    raf = 0;
    if (!live || !canvas.isConnected) return;                    // moved out of the page: wake() starts it again
    raf = requestAnimationFrame(frame);
    const dt = last ? Math.min(0.1, (now - last) / 1000) : 0;
    last = now;
    if (!still && now > cam.held) cam.yaw += dt * cam.spin;
    const dpr = Math.min(2, window.devicePixelRatio || 1), W = Math.round(canvas.clientWidth * dpr), H = Math.round(canvas.clientHeight * dpr);
    if (!W || !H) return;
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    gl.viewport(0, 0, W, H);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!cur) return;
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(prog);
    const b = cur.m.bounds, radius = Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]) / 2 || 1;
    const fade = Math.min(1, (now - shownAt) / 450), ease = 1 - Math.pow(1 - fade, 3);
    // framing: while it turns, the hull sweeps a circle (radius rxz) of height ry (in units of the scaled model); seen from the camera's
    // angle that is rxz wide and rxz * sin(pitch) + ry * cos(pitch) high. The camera backs off until both fit, with opts.fit of margin.
    const rxz = Math.hypot(b[3] - b[0], b[5] - b[2]) / 2 / radius, ry = (b[4] - b[1]) / 2 / radius;
    const halfV = 0.31, halfH = Math.atan(Math.tan(halfV) * W / H), high = rxz * Math.sin(cam.pitch) + ry * Math.abs(Math.cos(cam.pitch)) + 0.04;
    const c = s3dCamera(cam.pitch, (opts.fit || 1.1) * Math.max(rxz / Math.sin(halfH), high / Math.sin(halfV), 1.3) / cam.zoom);
    gl.uniformMatrix4fv(U('uProj'), false, s3dPerspective(0.62, W / H, 0.05, 50));
    gl.uniformMatrix4fv(U('uView'), false, c.view);
    gl.uniform3fv(U('uEye'), c.eye);
    gl.uniform3f(U('uCenter'), (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2);
    gl.uniform1f(U('uScale'), (0.9 + 0.1 * ease) / radius);
    gl.uniform1f(U('uYaw'), cam.yaw);
    gl.uniform1f(U('uLift'), still ? 0 : Math.sin(now / 1100) * 0.035);   // a slow hover, like the 2D picture's
    gl.uniform1f(U('uFade'), ease);
    gl.uniform3fv(U('uEdge'), edge);
    [['uDiffuse', 'uHasDiffuse', cur.diffuse, 0], ['uGlow', 'uHasGlow', cur.glow, 1]].forEach(([s, has, t, unit]) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.uniform1i(U(s), unit);
      gl.uniform1i(U(has), t ? 1 : 0);
    });
    const rim = cur.m.rim || {};
    gl.uniform3fv(U('uRim'), s3dColor(rim.color));
    gl.uniform1f(U('uRimStrength'), +rim.strength || 0);
    gl.uniform1f(U('uRimPower'), +rim.power || 1);
    gl.bindVertexArray(cur.mesh.vao);
    gl.drawElements(gl.TRIANGLES, cur.mesh.count, gl.UNSIGNED_INT, 0);
    gl.bindVertexArray(null);
  }
  const wake = () => { if (live && !raf && canvas.isConnected) { last = 0; raf = requestAnimationFrame(frame); } };

  // drag turns the ship (the spin waits a moment, then goes on from there); in the window also tilt and wheel zoom
  let drag = null;
  canvas.addEventListener('pointerdown', e => { drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); canvas.classList.add('held'); });
  canvas.addEventListener('pointermove', e => {
    if (!drag) return;
    cam.yaw += (e.clientX - drag[0]) * 0.012;
    if (opts.zoom) cam.pitch = Math.max(-1.3, Math.min(1.45, cam.pitch + (e.clientY - drag[1]) * 0.01));
    cam.held = performance.now() + 1800;
    drag = [e.clientX, e.clientY];
  });
  const up = () => { drag = null; canvas.classList.remove('held'); };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  if (opts.zoom) canvas.addEventListener('wheel', e => { e.preventDefault(); cam.zoom = Math.max(0.6, Math.min(3, cam.zoom * Math.exp(-e.deltaY * 0.0015))); }, { passive: false });
  canvas.addEventListener('webglcontextlost', () => { if (live) { live = false; opts.onlost?.(); } });    // the graphics driver restarted
  wake();

  return {
    async set(m) {                                            // the last one asked for wins, however long each takes to load
      const turn = ++asked;
      const [ms, diffuse, glow] = await Promise.all([mesh(m), texture(m.diffuse), texture(m.glow)]);
      if (!live || turn !== asked) return;
      if (cur?.m.lootId !== m.lootId) shownAt = performance.now();
      cur = { m, mesh: ms, diffuse, glow };
      wake();
    },
    key: () => cur?.m.lootId,
    edge(c) { edge = c; },
    wake,
    stop() { live = false; cancelAnimationFrame(raf); gl.getExtension('WEBGL_lose_context')?.loseContext(); },
  };
}

// /api/ship3d answers, once per lootId (asked again while there is no dump: it is made while the panel is open); one canvas and viewer per place (S3D_PLACES)
const S3D = { info: new Map(), places: {}, plain: new Set() };
// where shipStage draws: camera height (pitch), framing (fit) and whether the With / Without design switch is shown
const S3D_PLACES = {
  hangar: { pitch: 0.9, fit: 1.12, choose: true },       // Save editor > Hangar: the selected ship
  save: { pitch: 0.95, fit: 1.15 },                       // Saves page: the active save's card
  identity: { pitch: 0.85, fit: 1.1 },                    // Save editor: the card above the pilot's name
  pet: { pitch: 0.8, fit: 1.12 },                         // Save editor > P.E.T.: the P.E.T. of its level
};
function s3dInfo(lootId) {
  if (!S3D.info.has(lootId)) S3D.info.set(lootId, api('/api/ship3d?loot=' + encodeURIComponent(lootId))
    .then(d => { if (!d.ready) S3D.info.delete(lootId); return d; }, e => { S3D.info.delete(lootId); throw e; }));
  return S3D.info.get(lootId);
}

// a ship scene's ship: the 2D picture (fallback) until the 3D model of lootId (the look worn) is drawn over it. edge: [r, g, b] of the
// fresnel edge light (the company colour); place: a key of S3D_PLACES. The hangar's switch "With design / Without design" is remembered per
// look until the page is reloaded.
function shipStage(lootId, fallback, edge, place = 'hangar') {
  const stage = h('div', { class: 's3d-inline s3d-' + place }, h('div', { class: 's3d-fallback' }, fallback));
  if (!lootId) return stage;
  const cfg = S3D_PLACES[place];
  let pl = S3D.places[place];
  if (!pl) {
    pl = S3D.places[place] = { canvas: h('canvas', { class: 's3d-inline-canvas', title: T('Drag to turn') }) };
    const onlost = () => { delete S3D.places[place]; pl.canvas.closest('.s3d-inline')?.classList.remove('ready'); };     // back to the 2D picture; the next draw starts a new one
    try { pl.viewer = s3dViewer(pl.canvas, { ...cfg, onlost }); } catch (e) { pl.viewer = null; }
  }
  const viewer = pl.viewer;
  if (!viewer) return stage;
  if (edge) viewer.edge(edge);
  stage.append(h('div', { class: 's3d-shadow' }), pl.canvas);
  viewer.wake();
  (async () => {
    let d;
    try { d = await s3dInfo(lootId); } catch (e) { return; }
    if (!d.ready || !stage.isConnected) return;
    const choices = [d.design && ['design', T('With design')], d.base && ['base', T('Without design')]].filter(Boolean);
    if (!choices.length || (!d.design && lootId.includes('_design_'))) return;       // a design without a 3D model: its 2D picture, not the plain ship
    const pick = () => (cfg.choose && S3D.plain.has(lootId) && d.base) || d.design || d.base;
    const show = async () => {
      const m = pick();
      try { await viewer.set(m); } catch (e) { return; }
      if (stage.isConnected) stage.classList.add('ready');
    };
    if (cfg.choose && choices.length > 1) {
      const seg = h('div', { class: 'seg s3d-switch' }, choices.map(([k, t]) => h('button', { type: 'button', 'data-k': k, onclick: () => {
        k === 'base' ? S3D.plain.add(lootId) : S3D.plain.delete(lootId);
        seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.k === k));
        show();
      } }, t)));
      seg.querySelector('[data-k="' + (pick() === d.design ? 'design' : 'base') + '"]').classList.add('on');
      stage.append(seg);
    }
    show();
  })();
  return stage;
}

// the 3D window of a ship: lootId is the ship or design shown (ship_sentinel_design_sentinel-lava); the switch shows the plain ship
async function ship3dOpen(lootId, title) {
  let d;
  try { d = await s3dInfo(lootId); } catch (e) { return toast(e.message, 'err'); }
  if (!d.ready) {
    const m = modal({ title: T('3D view'), body: h('p', { class: 'desc' },
      T('The 3D models are not prepared yet. Close the game and press "Prepare the game images" on the Play page.')), foot: btn(T('Close'), () => m.close(), 'primary') });
    return;
  }
  if (!d.base && !d.design) return toast(T('The game client has no 3D model for this ship.'), 'info');
  const canvas = h('canvas', { class: 's3d-canvas' });
  const status = h('div', { class: 's3d-status muted small' });
  let viewer;
  try { viewer = s3dViewer(canvas, { zoom: true, fit: 1.3 }); } catch (e) { viewer = null; }
  if (!viewer) return toast(T("This window can't show 3D graphics (WebGL 2 is off)."), 'err');
  const choices = [d.design && ['design', T('With design')], d.base && ['base', T('Without design')]].filter(Boolean);
  let shown = choices[0][0];
  const seg = choices.length > 1 ? h('div', { class: 'seg' }, choices.map(([k, t]) => h('button', { class: k === shown ? 'on info' : '', type: 'button',
    onclick: ev => {
      shown = k;
      seg.querySelectorAll('button').forEach(b => { b.classList.toggle('on', b === ev.currentTarget); b.classList.toggle('info', b === ev.currentTarget); });
      show();
    } }, t))) : null;
  const caption = h('div', { class: 's3d-caption' });
  async function show() {
    const m = shown === 'design' ? d.design : d.base;
    caption.textContent = itemName(m.lootId);
    status.textContent = T('Loading…');
    try { await viewer.set(m); status.textContent = T('Drag to turn, scroll to zoom.'); } catch (e) { status.textContent = e.message; }
  }
  const md = modal({ title: title || itemName(lootId), wide: true, onclose: () => viewer.stop(),
    body: [h('div', { class: 's3d-stage' }, canvas, caption), h('div', { class: 'row between wrap', style: { gap: '10px' } }, seg || h('span'), status)],
    foot: btn(T('Close'), () => md.close(), 'primary') });
  show();
}
// the small 3D button over a ship's picture (in-game Hangar page)
const ship3dButton = (lootId, title) => h('button', { class: 'btn icon s3d-open', type: 'button', title: T('3D view'),
  onclick: e => { e.stopPropagation(); ship3dOpen(lootId, title); } }, icon('cube'), h('span', null, '3D'));
