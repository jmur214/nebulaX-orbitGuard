// Shared presentational primitives for the OSINT tool. Amber/slate "intel
// console" identity, distinct from the wargame's role colors but the same
// dark base so it reads as part of the one platform.
import React from 'react';

export const SEV_STYLE = {
  CRITICAL: 'text-red-400 border-red-900/60 bg-red-950/30',
  HIGH: 'text-orange-400 border-orange-900/60 bg-orange-950/30',
  ELEVATED: 'text-amber-400 border-amber-900/60 bg-amber-950/30',
  MEDIUM: 'text-amber-400 border-amber-900/60 bg-amber-950/30',
  NOMINAL: 'text-emerald-400 border-emerald-900/60 bg-emerald-950/20',
  LOW: 'text-emerald-400 border-emerald-900/60 bg-emerald-950/20',
  INFO: 'text-slate-400 border-slate-800 bg-slate-900/40',
};

export function SevBadge({ level }) {
  const key = (level || 'INFO').toUpperCase();
  const cls = SEV_STYLE[key] || SEV_STYLE.INFO;
  return (
    <span className={`inline-block px-2 py-0.5 text-[10px] font-bold tracking-wider border ${cls}`}>
      {key}
    </span>
  );
}

// A framed section with a header label.
export function Panel({ title, right, children, className = '' }) {
  return (
    <div className={`bg-slate-900/50 border border-amber-900/30 ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between px-4 py-2 border-b border-amber-900/20">
          <h3 className="text-[11px] font-bold tracking-[0.2em] text-amber-600 uppercase">{title}</h3>
          {right}
        </div>
      )}
      <div className="p-4">{children}</div>
    </div>
  );
}

// A big-number stat tile.
export function Tile({ label, value, sub, accent = 'text-white' }) {
  return (
    <div className="bg-slate-950 border border-slate-800 p-4">
      <div className="text-[10px] text-slate-500 tracking-widest uppercase">{label}</div>
      <div className={`text-3xl font-black tracking-tighter mt-1 ${accent}`}>{value}</div>
      {sub != null && <div className="text-[11px] text-slate-500 mt-1">{sub}</div>}
    </div>
  );
}

export function Empty({ children = 'NO DATA' }) {
  return <div className="text-center py-10 text-slate-600 text-xs tracking-widest">{children}</div>;
}

export function Loading() {
  return <div className="text-center py-10 text-amber-700/70 text-xs tracking-widest animate-pulse">ACQUIRING INTELLIGENCE&hellip;</div>;
}

// Horizontal probability/score meter (0..1 or 0..100 depending on `max`).
export function Meter({ value, max = 1, color = 'bg-amber-500' }) {
  const pct = Math.max(0, Math.min(100, (Number(value) / max) * 100 || 0));
  return (
    <div className="h-1.5 w-full bg-slate-800 overflow-hidden rounded-sm">
      <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function fmtTime(ts) {
  if (!ts) return '—';
  const d = new Date(ts);
  if (isNaN(d)) return String(ts);
  return d.toISOString().replace('T', ' ').slice(0, 16) + 'Z';
}

export function fmtRel(ts) {
  if (!ts) return '';
  const diff = new Date(ts) - new Date();
  const abs = Math.abs(diff);
  const h = Math.floor(abs / 3600000);
  const m = Math.floor((abs % 3600000) / 60000);
  const span = h > 0 ? `${h}h ${m}m` : `${m}m`;
  return diff >= 0 ? `T-${span}` : `${span} ago`;
}

export function SourceTag({ live }) {
  return live
    ? <span className="text-[10px] text-emerald-500 tracking-widest">● LIVE</span>
    : <span className="text-[10px] text-amber-600 tracking-widest">◐ CACHED</span>;
}
