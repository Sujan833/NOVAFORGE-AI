/* A slowly rotating 3D neural network drawn behind the sidebar.
   Nodes live in a 3D cloud, are projected with perspective, and are linked to their nearest
   neighbours; nearer nodes are larger and brighter, and pulses travel along some links. */
(function () {
  const sidebar = document.querySelector('.sidebar');
  if (!sidebar || !window.HTMLCanvasElement) return;
  const canvas = document.createElement('canvas');
  canvas.className = 'nf-neural';
  canvas.setAttribute('aria-hidden', 'true');
  sidebar.prepend(canvas);
  const ctx = canvas.getContext('2d');
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // nodes in a tall ellipsoid (layers of a "network")
  const N = 46;
  const nodes = [];
  for (let i = 0; i < N; i++) {
    const layer = (i % 5) - 2;                       // 5 loose layers along the depth axis
    nodes.push({
      x: (Math.random() - 0.5) * 1.6,
      y: (Math.random() - 0.5) * 3.2,
      z: layer * 0.32 + (Math.random() - 0.5) * 0.25,
      big: Math.random() < 0.22,
    });
  }
  // links: each node to its 3 nearest neighbours (in 3D)
  const links = [];
  nodes.forEach((a, i) => {
    nodes.map((b, j) => [j, (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2])
      .filter(([j]) => j !== i).sort((p, q) => p[1] - q[1]).slice(0, 3)
      .forEach(([j, d]) => { if (d < 0.9 && !links.some(l => (l[0] === j && l[1] === i))) links.push([i, j]); });
  });
  const pulses = links.filter(() => Math.random() < 0.18).map(l => ({ l, t: Math.random(), v: 0.15 + Math.random() * 0.25 }));

  let w = 0, h = 0, dpr = 1;
  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = sidebar.clientWidth; h = sidebar.clientHeight;
    canvas.width = Math.max(1, w * dpr); canvas.height = Math.max(1, h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function colors() {
    const light = document.documentElement.getAttribute('data-theme') === 'light';
    return light
      ? { line: [22, 101, 52], node: [21, 128, 61], glow: [34, 197, 94], k: 0.75 }
      : { line: [74, 222, 128], node: [187, 247, 208], glow: [34, 197, 94], k: 1 };
  }

  function draw(time) {
    const t = time / 1000;
    const ay = t * 0.12, ax = Math.sin(t * 0.07) * 0.35;      // slow turn and gentle tilt
    const cy = Math.cos(ay), sy = Math.sin(ay), cx = Math.cos(ax), sx = Math.sin(ax);
    const fov = 2.6;
    const P = nodes.map(n => {
      let x = n.x * cy + n.z * sy, z = -n.x * sy + n.z * cy;
      let y = n.y * cx - z * sx; z = n.y * sx + z * cx;
      const p = fov / (fov + z);                                   // perspective
      return { x: w / 2 + x * w * 0.4 * p, y: h * 0.6 + y * h * 0.15 * p, p, z };
    });
    const c = colors();
    ctx.clearRect(0, 0, w, h);
    // links, farther ones fainter
    for (const [i, j] of links) {
      const a = P[i], b = P[j], depth = (a.p + b.p) / 2;
      const alpha = Math.max(0, (depth - 0.55)) * 0.55 * c.k;
      ctx.strokeStyle = `rgba(${c.line},${alpha.toFixed(3)})`;
      ctx.lineWidth = 0.6 + depth * 0.5;
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    }
    // signals travelling along links
    for (const s of pulses) {
      if (!reduce) s.t = (s.t + s.v / 60) % 1;
      const a = P[s.l[0]], b = P[s.l[1]];
      const x = a.x + (b.x - a.x) * s.t, y = a.y + (b.y - a.y) * s.t, d = (a.p + b.p) / 2;
      const g = ctx.createRadialGradient(x, y, 0, x, y, 6 * d);
      g.addColorStop(0, `rgba(${c.node},${(0.9 * c.k).toFixed(2)})`); g.addColorStop(1, `rgba(${c.glow},0)`);
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, 6 * d, 0, Math.PI * 2); ctx.fill();
    }
    // nodes, back to front
    P.map((p, i) => [p, nodes[i]]).sort((u, v) => v[0].z - u[0].z).forEach(([p, n]) => {
      const r = (n.big ? 3.2 : 1.8) * p.p;
      const alpha = Math.min(1, Math.max(0.15, (p.p - 0.5) * 1.4)) * c.k;
      if (n.big) {
        const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 5);
        g.addColorStop(0, `rgba(${c.glow},${(0.35 * alpha).toFixed(3)})`); g.addColorStop(1, `rgba(${c.glow},0)`);
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, r * 5, 0, Math.PI * 2); ctx.fill();
      }
      ctx.fillStyle = `rgba(${c.node},${alpha.toFixed(3)})`;
      ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill();
    });
  }

  let running = false, last = 0;
  function loop(time) {
    if (!running) return;
    if (time - last > 33) { last = time; draw(time); }            // ~30 fps is plenty
    requestAnimationFrame(loop);
  }
  function start() {
    if (reduce) { draw(4000); return; }
    if (!running) { running = true; requestAnimationFrame(loop); }
  }
  function stop() { running = false; }

  resize();
  if (window.ResizeObserver) new ResizeObserver(() => { resize(); if (reduce || !running) draw(4000); }).observe(sidebar);
  else window.addEventListener('resize', resize);
  document.addEventListener('visibilitychange', () => (document.hidden ? stop() : start()));
  new MutationObserver(() => { if (reduce) draw(4000); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  start();
})();
