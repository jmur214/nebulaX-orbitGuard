// Formatting + shared presentational atoms for the OSINT console.
import React from 'react';

export const SEV = {
  CRITICAL: { text: 'text-og-crit', bg: 'bg-og-crit', ring: 'border-og-crit/50', soft: 'bg-og-crit/10', hex: '#FF5A5F' },
  HIGH: { text: 'text-og-high', bg: 'bg-og-high', ring: 'border-og-high/50', soft: 'bg-og-high/10', hex: '#FF9A3D' },
  MEDIUM: { text: 'text-og-med', bg: 'bg-og-med', ring: 'border-og-med/50', soft: 'bg-og-med/10', hex: '#F2CB4C' },
  LOW: { text: 'text-og-low', bg: 'bg-og-low', ring: 'border-og-low/50', soft: 'bg-og-low/10', hex: '#45C99A' },
  INFO: { text: 'text-og-info', bg: 'bg-og-info', ring: 'border-og-info/50', soft: 'bg-og-info/10', hex: '#7D8BA3' },
};
export const sevOf = (s) => SEV[(s || 'INFO').toUpperCase()] || SEV.INFO;

export const POSTURE = {
  SEVERE: { label: 'Severe', tone: SEV.CRITICAL },
  HIGH: { label: 'High', tone: SEV.CRITICAL },
  ELEVATED: { label: 'Elevated', tone: SEV.HIGH },
  GUARDED: { label: 'Guarded', tone: SEV.MEDIUM },
  NOMINAL: { label: 'Nominal', tone: SEV.LOW },
};

export function relTime(iso, now = Date.now()) {
  if (!iso) return '';
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return '';
  const d = t - now;
  const a = Math.abs(d);
  const m = Math.round(a / 60000);
  const span = m < 60 ? `${m}m` : m < 48 * 60 ? `${Math.round(m / 60)}h` : `${Math.round(m / 1440)}d`;
  return d >= 0 ? `in ${span}` : `${span} ago`;
}

export function fmtDate(iso, withTime = true) {
  if (!iso) return '—';
  const d = new Date(String(iso).includes('T') || String(iso).length > 10 ? iso : `${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return String(iso);
  const s = d.toISOString();
  return withTime ? `${s.slice(0, 10)} ${s.slice(11, 16)}Z` : s.slice(0, 10);
}

export const pct = (x, digits = 1) => (x == null ? '—' : `${(x * 100).toFixed(digits)}%`);

export function SevTag({ level, children }) {
  const s = sevOf(level);
  return (
    <span className={`og-label inline-flex items-center gap-1.5 px-1.5 py-0.5 border ${s.ring} ${s.soft} ${s.text}`}
      style={{ fontSize: 10 }}>
      <span className={`w-1.5 h-1.5 rounded-full ${s.bg}`} />
      {children || (level || 'INFO').toUpperCase()}
    </span>
  );
}

export function Tag({ children, tone = 'text-og-dim border-og-line2' }) {
  return <span className={`og-label inline-block px-1.5 py-0.5 border ${tone}`} style={{ fontSize: 10 }}>{children}</span>;
}

export function Section({ title, aside, children, className = '', pad = true }) {
  return (
    <section className={`bg-og-panel border border-og-line rounded-sm min-w-0 ${className}`}>
      {(title || aside) && (
        <header className="flex items-center justify-between gap-3 px-4 h-10 border-b border-og-line">
          <h2 className="og-label text-og-dim">{title}</h2>
          {aside}
        </header>
      )}
      <div className={pad ? 'p-4' : ''}>{children}</div>
    </section>
  );
}

export function Empty({ children }) {
  return <div className="py-10 text-center text-sm text-og-mute">{children}</div>;
}

// EPSS is a probability of exploitation in the next 30 days; show it as a bar
// on a log-ish scale so 0.5% and 50% are both legible.
export function EpssBar({ value }) {
  if (value == null) return <span className="text-og-mute text-xs">—</span>;
  const w = Math.max(3, Math.min(100, (Math.log10(value * 1000 + 1) / 3) * 100));
  const tone = value >= 0.5 ? 'bg-og-crit' : value >= 0.1 ? 'bg-og-high' : value >= 0.01 ? 'bg-og-med' : 'bg-og-info';
  return (
    <span className="inline-flex items-center gap-2 w-full">
      <span className="flex-1 h-1 bg-og-line2 rounded-full overflow-hidden min-w-[40px]">
        <span className={`block h-full ${tone}`} style={{ width: `${w}%` }} />
      </span>
      <span className="font-mono text-xs tnum text-og-text w-12 text-right">{pct(value, value < 0.1 ? 1 : 0)}</span>
    </span>
  );
}

export function cvssTone(score) {
  if (score == null) return 'text-og-mute';
  return score >= 9 ? 'text-og-crit' : score >= 7 ? 'text-og-high' : score >= 4 ? 'text-og-med' : 'text-og-low';
}

export const CATEGORY = {
  payload: { label: 'Payload', hex: '#6CC6EE' },
  rocket_body: { label: 'Rocket body', hex: '#A3AEC0' },
  debris: { label: 'Debris', hex: '#FF9A3D' },
};

export const SEGMENT = {
  space: { label: 'Space segment', tone: 'text-og-sky border-og-sky/40' },
  ground: { label: 'Ground segment', tone: 'text-og-amber border-og-amber/40' },
  general: { label: 'General IT', tone: 'text-og-dim border-og-line2' },
};

// CelesTrak SATCAT owner codes -> readable names.
export const OWNERS = {
  US: 'United States', CIS: 'Russia / CIS', PRC: 'China', JPN: 'Japan', FR: 'France', ESA: 'ESA',
  ARGN: 'Argentina', CA: 'Canada', ISS: 'ISS partners', IT: 'Italy', IND: 'India', SAUD: 'Saudi Arabia',
  UK: 'United Kingdom', GER: 'Germany', AD: 'Astra Dynamics', UNK: 'Unknown',
};
export const ownerName = (code) => OWNERS[code] || code || 'Unknown';

export function offsetLabel(ms) {
  const a = Math.abs(ms);
  if (a < 60000) return 'now';
  const h = Math.floor(a / 3600000), m = Math.round((a % 3600000) / 60000);
  const span = h ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}m`;
  return ms > 0 ? `+${span}` : `−${span}`;
}

export function localTime(t) {
  try {
    return new Date(t).toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false });
  } catch { return fmtDate(new Date(t).toISOString()); }
}
