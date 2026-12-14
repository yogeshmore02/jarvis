/* The holographic brain (WebGL points), the rings around it, and the small charts. */
const Core = (() => {
  const $ = id => document.getElementById(id), still = matchMedia("(prefers-reduced-motion:reduce)").matches;
  let state = "idle", density = .9, depth = .65, colour = [.66, .9, .95], level = 0;

  /* ---- rings ---- */
  const arc = (r, a, b) => { const p = t => [r * Math.cos(t * Math.PI / 180), r * Math.sin(t * Math.PI / 180)].map(v => v.toFixed(1)); return `M${p(a)}A${r} ${r} 0 ${b - a > 180 ? 1 : 0} 1 ${p(b)}`; };
  let ticks = "";
  for (let i = 0; i < 120; i++) { const a = i * 3 * Math.PI / 180, r = i % 10 ? 133 : 129; ticks += `M${(r * Math.cos(a)).toFixed(1)} ${(r * Math.sin(a)).toFixed(1)}L${(137 * Math.cos(a)).toFixed(1)} ${(137 * Math.sin(a)).toFixed(1)}`; }
  $("hud").innerHTML = `<circle r="122" stroke-opacity=".55"/><circle r="113" stroke-opacity=".25"/><g><path stroke-width="10" stroke-opacity=".22" d="${arc(122, -155, -115)}${arc(122, -62, -22)}${arc(122, 25, 60)}${arc(122, 118, 152)}"/><path d="${arc(122, -155, -115)}${arc(122, -62, -22)}${arc(122, 25, 60)}${arc(122, 118, 152)}" stroke-width="4"/></g>
    <g class="r"><path d="${ticks}" stroke-opacity=".45" stroke-width=".8"/><path d="${arc(105, 10, 70)}${arc(105, 190, 250)}" stroke-opacity=".5" stroke-dasharray="2 4"/></g>
    <ellipse rx="158" ry="36" stroke-opacity=".5" transform="rotate(4)"/><path d="${arc(172, -28, 28)}${arc(172, 152, 208)}" stroke-width="2"/><path d="${arc(179, -22, 22)}${arc(179, 158, 202)}" stroke-dasharray="1 4" stroke-width="5" stroke-opacity=".5"/>
    <path d="M0-142v13M0 142v-13M-142 0h13M142 0h-13" stroke-width="3"/>`;

  /* ---- brain shape: front is to the left ---- */
  let seed = 7; const rnd = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const fold = (x, y, z) => Math.sin(15 * x + 3.4 * Math.sin(6.5 * y + 2 * z) + 2 * Math.sin(9 * z - 4 * x)) * .6 + Math.sin(16 * y + 3.2 * Math.sin(6 * x - 2 * z) + 1.8 * Math.sin(10 * z + 3 * y)) * .6;
  const sphere = () => { const u = 2 * rnd() - 1, t = 2 * Math.PI * rnd(), s = Math.sqrt(1 - u * u); return [s * Math.cos(t), u, s * Math.sin(t)]; };
  const COUNT = 120000, data = new Float32Array(COUNT * 5);
  for (let n = 0; n < COUNT;) {
    const pick = rnd(); let [x, y, z] = sphere(), bright, px, py, pz;
    if (pick < .77) { // the two halves
      const side = rnd() < .5 ? -1 : 1, f = fold(x * 1.25, y, z * .8 + side), line = Math.exp(-((f / .17) ** 2));
      if (rnd() > line + .12) continue;
      const r = 1 - .045 * Math.exp(-((f / .3) ** 2));
      px = x * r; py = y * r * (y < 0 ? .5 : .74) + .12 + .05 * Math.cos(2 * x); pz = side * .3 + z * r * .4;
      if (px < -.2 && y < 0) py += (-.2 - px) * .16;
      if (pz * side < .02) continue;
      bright = .16 + .84 * line;
    } else if (pick < .87) { // temporal lobes
      const side = rnd() < .5 ? -1 : 1, f = Math.sin(8 * y + 2.2 * Math.sin(4 * x)), line = Math.exp(-((f / .2) ** 2));
      if (rnd() > line + .08) continue;
      px = x * .58 - .08; py = y * .23 - .3 - x * .05; pz = side * .46 + z * .22; bright = .35 + .6 * line;
    } else if (pick < .965) { // cerebellum, finely striped
      const line = Math.exp(-((Math.sin(24 * y + 3 * x) / .3) ** 2));
      if (rnd() > line + .08) continue;
      px = x * .36 + .58; py = y * .25 - .45; pz = z * .44; bright = .3 + .6 * line;
    } else { // brain stem
      const t = rnd(), a = 2 * Math.PI * rnd(), r = .13 - .05 * t;
      px = .24 + .13 * t + r * Math.cos(a); py = -.35 - .62 * t; pz = r * Math.sin(a); bright = .45;
    }
    data.set([px, py, pz, rnd() < .0015 ? 2.6 : bright, rnd()], n++ * 5);
  }
  const canvas = $("brain"), gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: false, antialias: false });
  let uniforms;
  if (gl) {
    const program = gl.createProgram();
    const add = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(s)); gl.attachShader(program, s); };
    add(gl.VERTEX_SHADER, `attribute vec3 p;attribute vec2 b;uniform float turn,time,size,depth,pulse;uniform vec2 scale;varying float v;
      void main(){float c=cos(turn),s=sin(turn);vec3 q=p*(1.+pulse*.035);q=vec3(q.x*c+q.z*s,q.y,q.z*c-q.x*s);
      float t=.16;q=vec3(q.x,q.y*cos(t)-q.z*sin(t),q.z*cos(t)+q.y*sin(t));float w=1.-q.z*.35*depth;
      gl_Position=vec4(q.xy*scale/w,0.,1.);float front=smoothstep(-.75,.6,q.z);
      float wave=pow(.5+.5*sin(time*2.2-p.x*5.+p.y*3.),6.);float blink=b.x>2.?.6+.4*sin(time*3.+b.y*40.):1.;
      v=min(b.x,1.6)*blink*mix(1.-.85*depth,1.,front)*(.8+wave*(.25+pulse*.7));gl_PointSize=size*(b.x>2.?3.6:1.5)/w;}`);
    add(gl.FRAGMENT_SHADER, `precision mediump float;uniform vec3 colour;varying float v;void main(){float d=length(gl_PointCoord-.5)*2.;float a=smoothstep(1.,.1,d);gl_FragColor=vec4(mix(colour,vec3(1.),clamp(v-.65,0.,.8)),a*v*.55);}`);
    gl.linkProgram(program); gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    const p = gl.getAttribLocation(program, "p"), b = gl.getAttribLocation(program, "b");
    gl.enableVertexAttribArray(p); gl.vertexAttribPointer(p, 3, gl.FLOAT, false, 20, 0);
    gl.enableVertexAttribArray(b); gl.vertexAttribPointer(b, 2, gl.FLOAT, false, 20, 12);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
    uniforms = Object.fromEntries(["turn", "time", "size", "depth", "pulse", "scale", "colour"].map(n => [n, gl.getUniformLocation(program, n)]));
  }
  function fit(c) { const d = Math.min(devicePixelRatio || 1, 2), w = Math.round(c.clientWidth * d), h = Math.round(c.clientHeight * d); if (c.width !== w || c.height !== h) { c.width = w; c.height = h; } return [w, h]; }
  function brain(t) {
    if (!gl) return;
    const [w, h] = fit(canvas), unit = Math.min(w / 400, h / 300) * 96;
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(uniforms.turn, still ? .3 : .42 * Math.sin(t * .35)); gl.uniform1f(uniforms.time, t * (state === "thinking" ? 2.4 : 1));
    gl.uniform1f(uniforms.size, Math.max(1.4, unit / 95)); gl.uniform1f(uniforms.depth, depth); gl.uniform1f(uniforms.pulse, level);
    gl.uniform2f(uniforms.scale, unit * 2 / w, unit * 2 / h); gl.uniform3fv(uniforms.colour, state === "waiting" ? [1, .78, .38] : colour);
    gl.drawArrays(gl.POINTS, 0, Math.round(COUNT * (.15 + .85 * density)));
  }

  /* ---- waveform: shows what Jarvis is doing, not recorded sound ---- */
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  let line = "#a9e6f2", shade = "#4f9db3";
  function wave(t) {
    const c = $("wave"), [w, h] = fit(c), g = c.getContext("2d"); if (!w) return;
    g.clearRect(0, 0, w, h); g.strokeStyle = shade; g.globalAlpha = .25; g.beginPath();
    for (let x = 0; x < w; x += w / 12) { g.moveTo(x, 0); g.lineTo(x, h); } for (let y = 0; y < h; y += h / 4) { g.moveTo(0, y); g.lineTo(w, y); } g.stroke();
    g.globalAlpha = 1; g.strokeStyle = line; g.lineWidth = 1.6; g.beginPath();
    for (let x = 0; x <= w; x += 2) { const s = x / w * 9 + t * 1.6, beat = Math.pow(Math.max(0, Math.sin(s * 1.7)), 14) * Math.sin(s * 19); const y = h / 2 - h * .42 * (.1 * Math.sin(s * 5) + beat * (.25 + level * .75)); x ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  }
  function chart(id, values, top) {
    const c = $(id), [w, h] = fit(c), g = c.getContext("2d"); g.clearRect(0, 0, w, h); if (!w || !values.length) return;
    const v = values.length > 1 ? values : [values[0], values[0]], max = top || Math.max(...v) * 1.15 || 1;
    g.beginPath(); v.forEach((n, i) => g.lineTo(i / (v.length - 1) * w, h - 2 - Math.min(1, n / max) * (h - 5)));
    g.strokeStyle = line; g.lineWidth = 1.6; g.stroke(); g.lineTo(w, h); g.lineTo(0, h); g.closePath();
    const fill = g.createLinearGradient(0, 0, 0, h); fill.addColorStop(0, shade + "bb"); fill.addColorStop(1, shade + "11"); g.fillStyle = fill; g.fill();
  }
  const goal = { idle: .08, listening: .45, thinking: .55, speaking: 1, waiting: .25 };
  let last = 0;
  function frame(ms) {
    requestAnimationFrame(frame);
    if (document.hidden || ms - last < 32) return; // about 30 pictures a second is plenty
    last = ms; const t = still ? 2 : ms / 1000;
    const target = goal[state] * (state === "speaking" && !still ? .55 + .45 * Math.abs(Math.sin(t * 7) * Math.sin(t * 3.1)) : 1);
    level += (target - level) * .15; brain(t); wave(t);
  }
  requestAnimationFrame(frame);
  return {
    chart, setState: s => { state = s; },
    look(o) { density = o.density; depth = o.depth; line = css("--c"); shade = css("--c2"); colour = [1, 3, 5].map(i => parseInt(line.slice(i, i + 2), 16) / 255); },
  };
})();
