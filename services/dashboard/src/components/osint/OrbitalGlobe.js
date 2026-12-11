// Live orbital globe for the OSINT console.
//
// A canvas orthographic projection of Natural Earth imagery with a computed
// day/night terminator, and every catalog object propagated in the browser
// with SGP4 (satellite.js) from its real TLE. No WebGL, no Cesium Ion, no
// network beyond the one texture: it renders the same everywhere.
//
// Time comes from an optional shared clock (scrub / speed up / pause), so the
// same globe shows "now" or replays an encounter at its closest approach.
//
// Coordinates: world (X, Y, Z) with Y toward the north pole and Z through
// (0°N, 0°E); view space has z toward the viewer. The view is centred on
// (lon0, lat0): view = Rx(lat0) · Ry(-lon0) · world.
import React, { useEffect, useMemo, useRef } from 'react';
import * as satellite from 'satellite.js';
import { CATEGORY } from './fmt';

const D2R = Math.PI / 180;
const RE_KM = 6371;
const PAIR_COLORS = ['#F0B341', '#FF6B6B'];

function sunDirection(date) {
  // Low-precision solar ephemeris (~0.01°), plenty for a terminator.
  const d = date.getTime() / 86400000 + 2440587.5 - 2451545.0;
  const g = (357.529 + 0.98560028 * d) * D2R;
  const q = 280.459 + 0.98564736 * d;
  const L = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * D2R;
  const e = (23.439 - 0.00000036 * d) * D2R;
  const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L));
  const dec = Math.asin(Math.sin(e) * Math.sin(L));
  const lon = ra - satellite.gstime(date);
  return [Math.cos(dec) * Math.sin(lon), Math.sin(dec), Math.cos(dec) * Math.cos(lon)];
}

function state(satrec, date) {
  const pv = satellite.propagate(satrec, date);
  if (!pv || !pv.position) return null;
  const g = satellite.eciToGeodetic(pv.position, satellite.gstime(date));
  if (!Number.isFinite(g.latitude) || !Number.isFinite(g.height) || g.height < 80) return null;
  return { lat: g.latitude, lon: g.longitude, alt: g.height, eci: pv.position };
}

const wrapPi = (a) => Math.atan2(Math.sin(a), Math.cos(a));

export default function OrbitalGlobe({
  satellites = [], selectedId = null, onSelect, highlight = {}, height = 460,
  clock = null, pair = null, station = null, onPairDistance,
  // The static preview inlines the texture and sets window.__OG_EARTH__.
  textureUrl = (typeof window !== 'undefined' && window.__OG_EARTH__) || '/osint/earth.jpg', showLegend = true,
}) {
  const wrapRef = useRef(null);
  const canvasRef = useRef(null);
  const infoRef = useRef(null);
  const props = useRef({});
  props.current = { selectedId, onSelect, highlight, clock, pair, station, onPairDistance };

  const recs = useMemo(() => {
    const out = [];
    for (const s of satellites) {
      if (!s.tle?.line1 || !s.tle?.line2) continue;
      try {
        const satrec = satellite.twoline2satrec(s.tle.line1, s.tle.line2);
        if (satrec.error) continue;
        out.push({ sat: s, satrec, id: s.norad_id, name: s.sat_name, cat: s.category || 'payload', own: !!s.own,
          periodMin: s.elements?.period_min || (2 * Math.PI) / satrec.no });
      } catch { /* skip malformed TLE */ }
    }
    return out;
  }, [satellites]);
  const recsRef = useRef(recs);
  recsRef.current = recs;

  useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    const ctx = canvas.getContext('2d');
    const st = {
      lon0: -30 * D2R, lat0: 22 * D2R, target: null, lastInteract: 0,
      drag: null, hover: null, size: 0, dpr: 1, R: 0, cx: 0, cy: 0,
      tex: null, buf: null, bufCtx: null, img: null, vx: null, vy: null, vz: null, idx: null, n: 0, B: 0,
      sun: null, sunAt: -1e15, posAt: -1e15, tracks: {}, focusKey: null,
      lastRot: null, raf: 0, lastT: performance.now(), alive: true, lastDistAt: 0,
    };
    const simNow = () => (props.current.clock ? props.current.clock.now() : Date.now());

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      const cc = c.getContext('2d');
      cc.drawImage(img, 0, 0);
      st.tex = { data: cc.getImageData(0, 0, c.width, c.height).data, w: c.width, h: c.height };
      st.lastRot = null;
    };
    img.src = textureUrl;

    function resize() {
      const w = wrap.clientWidth;
      const size = Math.max(160, Math.min(w, height));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(height * dpr);
      canvas.style.width = `${w}px`; canvas.style.height = `${height}px`;
      st.dpr = dpr; st.size = size;
      st.R = (size / 2 - 18) * dpr; st.cx = (w / 2) * dpr; st.cy = (height / 2) * dpr;
      const B = Math.min(720, Math.round(2 * st.R * 0.8));
      if (B !== st.B) {
        st.B = B;
        st.buf = document.createElement('canvas'); st.buf.width = B; st.buf.height = B;
        st.bufCtx = st.buf.getContext('2d');
        st.img = st.bufCtx.createImageData(B, B);
        const vx = [], vy = [], vz = [], idx = [];
        for (let j = 0; j < B; j++) {
          for (let i = 0; i < B; i++) {
            const x = ((i + 0.5) / B) * 2 - 1, y = 1 - ((j + 0.5) / B) * 2;
            const r2 = x * x + y * y;
            if (r2 <= 1) { vx.push(x); vy.push(y); vz.push(Math.sqrt(1 - r2)); idx.push(j * B + i); }
          }
        }
        st.vx = Float32Array.from(vx); st.vy = Float32Array.from(vy); st.vz = Float32Array.from(vz);
        st.idx = Uint32Array.from(idx); st.n = idx.length;
      }
      st.lastRot = null;
    }
    const ro = new ResizeObserver(resize);
    ro.observe(wrap);
    resize();

    function renderEarth() {
      if (!st.tex || !st.img || !st.sun) return;
      const { data: T, w: TW, h: TH } = st.tex;
      const out = st.img.data;
      const cl = Math.cos(st.lon0), sl = Math.sin(st.lon0), cp = Math.cos(st.lat0), sp = Math.sin(st.lat0);
      const [sx, sy, sz] = st.sun;
      const { vx, vy, vz, idx, n } = st;
      const TWO_PI = 2 * Math.PI;
      for (let k = 0; k < n; k++) {
        const x = vx[k], y = vy[k], z = vz[k];
        const y1 = y * cp + z * sp, z1 = -y * sp + z * cp;
        const X = x * cl + z1 * sl, Z = -x * sl + z1 * cl, Y = y1;
        let u = (((Math.atan2(X, Z) + Math.PI) / TWO_PI) * TW) | 0;
        let v = (((Math.PI / 2 - Math.asin(Y)) / Math.PI) * TH) | 0;
        if (u >= TW) u = TW - 1; if (v >= TH) v = TH - 1;
        const ti = (v * TW + u) * 4;
        const cosZ = X * sx + Y * sy + Z * sz;
        const l = cosZ > 0.08 ? 1 : cosZ < -0.08 ? 0 : (cosZ + 0.08) / 0.16;
        const limb = 0.38 + 0.62 * z;
        const f = (0.13 + 0.62 * l) * limb;
        const r = T[ti], g = T[ti + 1], b = T[ti + 2];
        const grey = 0.3 * r + 0.59 * g + 0.11 * b;
        const o = idx[k] * 4;
        out[o] = (r * 0.7 + grey * 0.3) * f;
        out[o + 1] = (g * 0.72 + grey * 0.28) * f;
        out[o + 2] = Math.min(255, (b * 0.8 + grey * 0.2) * f + (1 - l) * 16 * limb);
        out[o + 3] = 255;
      }
      st.bufCtx.putImageData(st.img, 0, 0);
    }

    function project(lat, lon, r) {
      const cphi = Math.cos(lat);
      const X = r * cphi * Math.sin(lon), Y = r * Math.sin(lat), Z = r * cphi * Math.cos(lon);
      const cl = Math.cos(st.lon0), sl = Math.sin(st.lon0), cp = Math.cos(st.lat0), sp = Math.sin(st.lat0);
      const x1 = X * cl - Z * sl, z1 = X * sl + Z * cl;
      const y = Y * cp - z1 * sp, z = Y * sp + z1 * cp, x = x1;
      return { sx: st.cx + x * st.R, sy: st.cy - y * st.R, z, vis: z > 0 || x * x + y * y > 1 };
    }

    function drawGraticule() {
      ctx.lineWidth = 1 * st.dpr;
      const line = (pts, strong) => {
        ctx.strokeStyle = strong ? 'rgba(150,175,210,0.20)' : 'rgba(150,175,210,0.08)';
        ctx.beginPath();
        let pen = false;
        for (const [la, lo] of pts) {
          const p = project(la * D2R, lo * D2R, 1.0005);
          if (p.z > 0) { if (pen) ctx.lineTo(p.sx, p.sy); else ctx.moveTo(p.sx, p.sy); pen = true; } else pen = false;
        }
        ctx.stroke();
      };
      for (let la = -60; la <= 60; la += 30) {
        const pts = []; for (let lo = -180; lo <= 180; lo += 3) pts.push([la, lo]); line(pts, la === 0);
      }
      for (let lo = -180; lo < 180; lo += 30) {
        const pts = []; for (let la = -90; la <= 90; la += 3) pts.push([la, lo]); line(pts, false);
      }
    }

    function updatePositions(t) {
      const date = new Date(t);
      for (const r of recsRef.current) {
        const g = state(r.satrec, date);
        r.ok = !!g;
        if (g) { r.lat = g.lat; r.lon = g.lon; r.alt = g.alt; r.eci = g.eci; }
      }
    }

    function trackFor(rec, t) {
      const pts = [];
      const steps = 180;
      const span = Math.min(rec.periodMin, 24 * 60) * 60000;
      for (let i = 0; i <= steps; i++) pts.push(state(rec.satrec, new Date(t - span * 0.15 + (span * i) / steps)));
      return pts;
    }

    function drawTrack(pts, color) {
      if (!pts) return;
      ctx.lineWidth = 1.5 * st.dpr;
      let prev = null;
      for (const g of pts) {
        if (!g) { prev = null; continue; }
        const p = project(g.lat, g.lon, 1 + g.alt / RE_KM);
        if (prev && Math.abs(p.sx - prev.sx) < st.R) {
          ctx.globalAlpha = p.vis && prev.vis ? 0.85 : 0.18;
          ctx.strokeStyle = color;
          ctx.beginPath(); ctx.moveTo(prev.sx, prev.sy); ctx.lineTo(p.sx, p.sy); ctx.stroke();
        }
        prev = p;
      }
      ctx.globalAlpha = 1;
    }

    const label = (r, color, text) => {
      if (!r?.vis) return;
      ctx.font = `600 ${11 * st.dpr}px "IBM Plex Sans", system-ui, sans-serif`;
      const t = text || r.name;
      const tw = ctx.measureText(t).width;
      const x = r.sx + 9 * st.dpr, y = r.sy - 9 * st.dpr;
      ctx.fillStyle = 'rgba(9,13,20,0.85)';
      ctx.fillRect(x - 4 * st.dpr, y - 11 * st.dpr, tw + 8 * st.dpr, 16 * st.dpr);
      ctx.fillStyle = color;
      ctx.fillText(t, x, y + 1 * st.dpr);
    };

    function frame(tFrame) {
      if (!st.alive) return;
      const dt = Math.min(0.1, (tFrame - st.lastT) / 1000);
      st.lastT = tFrame;
      const P = props.current;
      const now = simNow();
      const fast = P.clock && (!P.clock.live);
      if (Math.abs(now - st.sunAt) > 30000) { st.sun = sunDirection(new Date(now)); st.sunAt = now; st.lastRot = null; }
      if (fast || Date.now() - st.posAt > 1000) { updatePositions(now); st.posAt = Date.now(); }

      const pairIds = P.pair || [];
      const focusKey = pairIds.length ? `pair:${pairIds.join(',')}` : P.selectedId != null ? `sel:${P.selectedId}` : null;
      if (focusKey !== st.focusKey) {
        st.focusKey = focusKey; st.tracks = {};
        const r = recsRef.current.find((x) => x.id === (pairIds[0] ?? P.selectedId));
        if (r?.ok) st.target = { lon: r.lon, lat: Math.max(-1.1, Math.min(1.1, r.lat)) };
      }
      const focusIds = pairIds.length ? pairIds : P.selectedId != null ? [P.selectedId] : [];
      for (const id of focusIds) {
        const tr = st.tracks[id];
        if (!tr || Math.abs(now - tr.t) > 10 * 60000) {
          const r = recsRef.current.find((x) => x.id === id);
          st.tracks[id] = r ? { t: now, pts: trackFor(r, now) } : { t: now, pts: null };
        }
      }

      if (pairIds.length) {
        // keep the encounter in view as it plays
        const r = recsRef.current.find((x) => x.id === pairIds[0]);
        if (r?.ok && !st.drag && Date.now() - st.lastInteract > 2500) {
          st.target = { lon: r.lon, lat: Math.max(-1.1, Math.min(1.1, r.lat)) };
        }
      }
      if (st.target) {
        const dl = wrapPi(st.target.lon - st.lon0), dp = st.target.lat - st.lat0;
        st.lon0 += dl * Math.min(1, dt * 4); st.lat0 += dp * Math.min(1, dt * 4);
        if (Math.abs(dl) < 0.002 && Math.abs(dp) < 0.002) st.target = null;
      } else if (!st.drag && Date.now() - st.lastInteract > 3000 && !focusIds.length) {
        st.lon0 = wrapPi(st.lon0 + dt * 3.5 * D2R);
      }

      const rotKey = `${st.lon0.toFixed(4)}|${st.lat0.toFixed(4)}|${st.sunAt}`;
      if (rotKey !== st.lastRot) { renderEarth(); st.lastRot = rotKey; }

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const glow = ctx.createRadialGradient(st.cx, st.cy, st.R * 0.96, st.cx, st.cy, st.R * 1.12);
      glow.addColorStop(0, 'rgba(108,198,238,0.28)');
      glow.addColorStop(1, 'rgba(108,198,238,0)');
      ctx.fillStyle = glow;
      ctx.beginPath(); ctx.arc(st.cx, st.cy, st.R * 1.12, 0, Math.PI * 2); ctx.fill();
      if (st.tex && st.sun) {
        ctx.imageSmoothingEnabled = true;
        ctx.drawImage(st.buf, st.cx - st.R, st.cy - st.R, 2 * st.R, 2 * st.R);
      } else {
        ctx.fillStyle = '#122033'; ctx.beginPath(); ctx.arc(st.cx, st.cy, st.R, 0, Math.PI * 2); ctx.fill();
      }
      ctx.strokeStyle = 'rgba(108,198,238,0.35)'; ctx.lineWidth = 1 * st.dpr;
      ctx.beginPath(); ctx.arc(st.cx, st.cy, st.R, 0, Math.PI * 2); ctx.stroke();
      drawGraticule();

      // ground station
      if (P.station) {
        const g = project(P.station.lat * D2R, P.station.lon * D2R, 1.001);
        if (g.z > 0) {
          ctx.fillStyle = '#45C99A'; ctx.strokeStyle = '#090D14'; ctx.lineWidth = 1.5 * st.dpr;
          const s = 5 * st.dpr;
          ctx.beginPath(); ctx.moveTo(g.sx, g.sy - s); ctx.lineTo(g.sx + s, g.sy); ctx.lineTo(g.sx, g.sy + s); ctx.lineTo(g.sx - s, g.sy); ctx.closePath();
          ctx.fill(); ctx.stroke();
          label({ vis: true, sx: g.sx, sy: g.sy }, '#45C99A', P.station.name);
        }
      }

      focusIds.forEach((id, i) => drawTrack(st.tracks[id]?.pts, pairIds.length ? PAIR_COLORS[i] : PAIR_COLORS[0]));

      const hl = P.highlight || {};
      const pulse = 0.5 + 0.5 * Math.sin(tFrame / 380);
      let visible = 0;
      for (const r of recsRef.current) {
        r.vis = false;
        if (!r.ok) continue;
        const p = project(r.lat, r.lon, 1 + r.alt / RE_KM);
        r.sx = p.sx; r.sy = p.sy; r.vis = p.vis;
        if (!p.vis) continue;
        visible++;
        const dim = pairIds.length && !pairIds.includes(r.id);
        const col = r.own ? '#F0B341' : (CATEGORY[r.cat] || CATEGORY.payload).hex;
        const size = (r.own ? 3.4 : r.cat === 'payload' ? 2.4 : 1.7) * st.dpr;
        ctx.globalAlpha = dim ? 0.25 : r.cat === 'rocket_body' ? 0.7 : 1;
        ctx.fillStyle = col;
        ctx.beginPath(); ctx.arc(p.sx, p.sy, size, 0, Math.PI * 2); ctx.fill();
        ctx.globalAlpha = 1;
        const h = hl[r.id];
        if (h && !pairIds.length) {
          ctx.strokeStyle = h === 'CRITICAL' ? `rgba(255,90,95,${0.45 + 0.55 * pulse})`
            : h === 'HIGH' ? `rgba(255,154,61,${0.45 + 0.55 * pulse})` : `rgba(242,203,76,${0.4 + 0.5 * pulse})`;
          ctx.lineWidth = 1.5 * st.dpr;
          ctx.beginPath(); ctx.arc(p.sx, p.sy, (6 + 3 * pulse) * st.dpr, 0, Math.PI * 2); ctx.stroke();
        }
      }

      // encounter: both objects, the line between them, live separation
      if (pairIds.length === 2) {
        const [a, b] = pairIds.map((id) => recsRef.current.find((x) => x.id === id));
        if (a?.ok && b?.ok) {
          const d = Math.hypot(a.eci.x - b.eci.x, a.eci.y - b.eci.y, a.eci.z - b.eci.z);
          if (a.vis && b.vis) {
            ctx.strokeStyle = 'rgba(230,235,242,0.6)'; ctx.setLineDash([4 * st.dpr, 4 * st.dpr]); ctx.lineWidth = 1 * st.dpr;
            ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.stroke(); ctx.setLineDash([]);
          }
          [a, b].forEach((r, i) => {
            if (!r.vis) return;
            ctx.strokeStyle = PAIR_COLORS[i]; ctx.lineWidth = 2 * st.dpr;
            ctx.beginPath(); ctx.arc(r.sx, r.sy, 7 * st.dpr, 0, Math.PI * 2); ctx.stroke();
          });
          label(a, PAIR_COLORS[0]);
          label({ ...b, sy: b.sy + 22 * st.dpr }, PAIR_COLORS[1], b.name);
          if (P.onPairDistance && Date.now() - st.lastDistAt > 200) { st.lastDistAt = Date.now(); P.onPairDistance(d); }
        }
      } else {
        const sel = recsRef.current.find((x) => x.id === P.selectedId);
        if (sel?.vis) {
          ctx.strokeStyle = '#F0B341'; ctx.lineWidth = 2 * st.dpr;
          ctx.beginPath(); ctx.arc(sel.sx, sel.sy, 7 * st.dpr, 0, Math.PI * 2); ctx.stroke();
          label(sel, '#F0B341');
        }
        for (const r of recsRef.current) if (r.own && r.vis && r.id !== P.selectedId) label(r, '#F0B341');
      }
      if (st.hover && !(pairIds.includes(st.hover.id))) label(st.hover, '#E6EBF2');

      if (infoRef.current) {
        infoRef.current.textContent = `${recsRef.current.length} objects · ${visible} in view · SGP4`;
      }
      st.raf = requestAnimationFrame(frame);
    }

    const pos = (e) => {
      const b = canvas.getBoundingClientRect();
      return { x: (e.clientX - b.left) * st.dpr, y: (e.clientY - b.top) * st.dpr };
    };
    const nearest = (p) => {
      let best = null, bd = (12 * st.dpr) ** 2;
      for (const r of recsRef.current) {
        if (!r.vis) continue;
        const d = (r.sx - p.x) ** 2 + (r.sy - p.y) ** 2;
        if (d < bd) { bd = d; best = r; }
      }
      return best;
    };
    const onDown = (e) => {
      st.drag = { ...pos(e), moved: 0 };
      st.target = null; st.lastInteract = Date.now();
      canvas.setPointerCapture?.(e.pointerId);
    };
    const onMove = (e) => {
      const p = pos(e);
      if (st.drag) {
        const dx = p.x - st.drag.x, dy = p.y - st.drag.y;
        st.drag.moved += Math.abs(dx) + Math.abs(dy);
        st.lon0 = wrapPi(st.lon0 - dx / st.R);
        st.lat0 = Math.max(-1.3, Math.min(1.3, st.lat0 + dy / st.R));
        st.drag.x = p.x; st.drag.y = p.y; st.lastInteract = Date.now();
        return;
      }
      st.hover = nearest(p);
      canvas.style.cursor = st.hover ? 'pointer' : 'grab';
    };
    const onUp = (e) => {
      const click = st.drag && st.drag.moved < 5 * st.dpr;
      st.drag = null; st.lastInteract = Date.now();
      if (click) {
        const hit = nearest(pos(e));
        props.current.onSelect?.(hit ? hit.sat : null);
      }
    };
    const onLeave = () => { st.hover = null; };
    canvas.addEventListener('pointerdown', onDown);
    canvas.addEventListener('pointermove', onMove);
    canvas.addEventListener('pointerup', onUp);
    canvas.addEventListener('pointerleave', onLeave);
    st.raf = requestAnimationFrame(frame);

    return () => {
      st.alive = false;
      cancelAnimationFrame(st.raf);
      ro.disconnect();
      canvas.removeEventListener('pointerdown', onDown);
      canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointerleave', onLeave);
    };
  }, [height, textureUrl]);

  return (
    <div ref={wrapRef} className="relative w-full select-none" style={{ height }}>
      <canvas ref={canvasRef} className="block touch-none" style={{ cursor: 'grab' }}
        aria-label="Interactive globe of tracked satellites. Drag to rotate, click an object for details." role="img" />
      <div className="absolute left-3 top-3 font-mono text-[11px] text-og-mute tnum bg-og-bg/70 px-1.5 py-0.5" ref={infoRef} />
      {showLegend && (
        <div className="absolute left-3 bottom-3 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-og-dim bg-og-bg/70 px-2 py-1">
          <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-og-amber" />Astra-1 (ours)</span>
          {Object.entries(CATEGORY).map(([k, c]) => (
            <span key={k} className="inline-flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full" style={{ background: c.hex }} />{c.label}
            </span>
          ))}
          <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full border-2 border-og-crit" />Close approach</span>
          {station && <span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rotate-45 bg-og-low" />Ground station</span>}
        </div>
      )}
      <div className="absolute right-3 bottom-3 text-[11px] text-og-mute bg-og-bg/70 px-1.5 py-0.5">Drag to rotate · click an object</div>
    </div>
  );
}
