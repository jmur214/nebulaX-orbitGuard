// OrbitGuard OSINT console: the standalone space + cyber situational-awareness
// surface of the platform. Runs against the live API (pages/osint.js) or a
// snapshot (the static preview build): see ./source.js.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Drawer, { resolve } from './Drawer';
import { POSTURE, SevTag } from './fmt';
import { createClock } from './clock';
import { STATIONS } from './passes';
import {
  BriefingView, OrbitView, PassesView, VulnView, ThreatView, EnvironmentView, WatchView, FrameworksView,
} from './views';

function loadStation() {
  try {
    const s = JSON.parse(window.localStorage.getItem('og-station') || 'null');
    if (s && Number.isFinite(s.lat) && Number.isFinite(s.lon)) return s;
  } catch { /* storage blocked: use the default */ }
  return STATIONS[0];
}

const VIEWS = [
  { id: 'briefing', label: 'Briefing' },
  { id: 'orbit', label: 'Orbit' },
  { id: 'passes', label: 'Pass planner' },
  { id: 'vulnerabilities', label: 'Vulnerabilities' },
  { id: 'threats', label: 'Threat indicators' },
  { id: 'environment', label: 'Space environment' },
  { id: 'watchlist', label: 'Watchlist' },
  { id: 'frameworks', label: 'Frameworks' },
];
const VIEW_IDS = new Set(VIEWS.map((v) => v.id));

function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden>
      <circle cx="16" cy="16" r="6" fill="#F0B341" />
      <ellipse cx="16" cy="16" rx="14" ry="5.5" fill="none" stroke="#6CC6EE" strokeWidth="1.6" transform="rotate(-28 16 16)" />
      <circle cx="27.2" cy="10.4" r="1.9" fill="#E6EBF2" />
    </svg>
  );
}

// ------------------------------------------------------------------- Search
function useIndex(data) {
  return useMemo(() => {
    const idx = [];
    for (const s of data.satellites?.satellites || []) {
      idx.push({ group: 'Satellites', ref: { type: 'satellite', id: s.norad_id }, title: s.sat_name,
        sub: `NORAD ${s.norad_id}${s.elements ? ` · ${s.elements.regime}` : ''}`, hay: `${s.sat_name} ${s.norad_id}`.toLowerCase() });
    }
    for (const c of data.cves?.cves || []) {
      idx.push({ group: 'Vulnerabilities', ref: { type: 'cve', id: c.cve_id }, title: c.cve_id,
        sub: c.kev_product || (c.description || '').slice(0, 70), kev: c.kev,
        hay: `${c.cve_id} ${c.kev_product || ''} ${c.description || ''}`.toLowerCase() });
    }
    for (const i of data.iocs?.iocs || []) {
      idx.push({ group: 'Threat indicators', ref: { type: 'indicator', id: i.ioc }, title: i.ioc,
        sub: `${i.malware || 'indicator'} · ${i.status || ''}`, hay: `${i.ioc} ${i.malware || ''} ${i.as_name || ''}`.toLowerCase() });
    }
    for (const l of data.space?.launches || []) {
      idx.push({ group: 'Launches', ref: { type: 'launch', id: l.name }, title: l.name, sub: l.provider || '',
        hay: `${l.name} ${l.provider || ''} ${l.location || ''}`.toLowerCase() });
    }
    for (const a of data.briefing?.inventory || []) {
      idx.push({ group: 'Your stack', ref: { type: 'asset', id: a.asset }, title: a.asset, sub: a.role,
        hay: `${a.asset} ${a.role}`.toLowerCase() });
    }
    return idx;
  }, [data]);
}

function Search({ data, open }) {
  const index = useIndex(data);
  const [q, setQ] = useState('');
  const [active, setActive] = useState(0);
  const [focused, setFocused] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    const k = (e) => {
      const typing = /input|textarea|select/i.test(document.activeElement?.tagName || '');
      if (e.key === '/' && !typing) { e.preventDefault(); inputRef.current?.focus(); }
    };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, []);

  const results = useMemo(() => {
    const ql = q.trim().toLowerCase();
    if (!ql) return [];
    const scored = [];
    for (const r of index) {
      const t = r.title.toLowerCase();
      const s = t === ql ? 0 : t.startsWith(ql) ? 1 : r.hay.includes(ql) ? 2 : -1;
      if (s >= 0) scored.push([s, r]);
    }
    scored.sort((a, b) => a[0] - b[0]);
    const per = {};
    return scored.map(([, r]) => r).filter((r) => (per[r.group] = (per[r.group] || 0) + 1) <= 5).slice(0, 14);
  }, [q, index]);

  const choose = (r) => { open(r.ref); setQ(''); inputRef.current?.blur(); };
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(results.length - 1, a + 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === 'Enter' && results[active]) choose(results[active]);
    else if (e.key === 'Escape') { setQ(''); inputRef.current?.blur(); }
  };

  let lastGroup = null;
  return (
    <div className="relative w-full max-w-xl">
      <input id="og-search" ref={inputRef} value={q} autoComplete="off" spellCheck={false}
        onChange={(e) => { setQ(e.target.value); setActive(0); }} onKeyDown={onKey}
        onFocus={() => setFocused(true)} onBlur={() => setTimeout(() => setFocused(false), 150)}
        placeholder="Search satellites, CVEs, IPs, launches…"
        className="w-full bg-og-bg border border-og-line2 pl-9 pr-10 h-9 text-sm text-og-text outline-none focus:border-og-amber"
        aria-label="Search the intel" />
      <svg className="absolute left-3 top-2.5 text-og-mute" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
        <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" />
      </svg>
      <kbd className="absolute right-2.5 top-2 font-mono text-[11px] text-og-mute border border-og-line2 px-1.5">/</kbd>
      {focused && q.trim() && (
        <div className="absolute z-30 left-0 right-0 mt-1 bg-og-raised border border-og-line2 shadow-2xl max-h-[70vh] overflow-y-auto og-scroll">
          {results.length === 0 ? (
            <div className="px-4 py-3 text-sm text-og-dim">
              No intel matches <span className="font-mono text-og-text">{q}</span>. For an IP or domain, that means it isn't in the current threat feeds.
            </div>
          ) : results.map((r, i) => {
            const head = r.group !== lastGroup ? (lastGroup = r.group) : null;
            return (
              <React.Fragment key={`${r.group}-${r.title}`}>
                {head && <div className="og-label text-og-mute px-4 pt-3 pb-1" style={{ fontSize: 10 }}>{head}</div>}
                <button onMouseDown={(e) => e.preventDefault()} onClick={() => choose(r)} onMouseEnter={() => setActive(i)}
                  className={`w-full text-left px-4 py-2 flex items-center gap-3 ${i === active ? 'bg-og-line' : ''}`}>
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm text-og-text truncate">{r.title}</span>
                    <span className="block text-xs text-og-mute truncate">{r.sub}</span>
                  </span>
                  {r.kev && <SevTag level="CRITICAL">KEV</SevTag>}
                </button>
              </React.Fragment>
            );
          })}
        </div>
      )}
    </div>
  );
}

// -------------------------------------------------------------------- Shell
export default function OsintApp({ source, platformHref = '/' }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [view, setView] = useState('briefing');
  const [ref, setRef] = useState(null);
  const [selected, setSelected] = useState(null);
  const [encounter, setEncounter] = useState(null);
  const [station, setStationState] = useState(STATIONS[0]);
  const clock = useMemo(() => createClock(), []);
  useEffect(() => { setStationState(loadStation()); }, []);
  const setStation = useCallback((st) => {
    setStationState(st);
    try { window.localStorage.setItem('og-station', JSON.stringify(st)); } catch { /* not persisted */ }
  }, []);

  const load = useCallback(async () => {
    try {
      const d = await source.load();
      setData(d); setError(null);
    } catch (e) {
      setError(String(e.message || e));
    }
  }, [source]);

  useEffect(() => {
    load();
    if (!source.live) return undefined;
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [load, source]);

  useEffect(() => {
    const fromHash = () => {
      const h = (window.location.hash || '').slice(1);
      setView(VIEW_IDS.has(h) ? h : 'briefing');
    };
    fromHash();
    window.addEventListener('hashchange', fromHash);
    return () => window.removeEventListener('hashchange', fromHash);
  }, []);

  const go = useCallback((id) => {
    if (window.location.hash.slice(1) !== id) window.location.hash = id;
    setView(id);
    window.scrollTo({ top: 0 });
  }, []);

  const startEncounter = useCallback((pair, tca) => {
    setRef(null); setSelected(null);
    setEncounter({ pair, tca });
    clock.set(new Date(tca).getTime() - 5 * 60e3); clock.setRate(10); clock.play();
    go('orbit');
  }, [clock, go]);

  const open = useCallback((r) => {
    if (r?.type === 'focus') { setRef(null); setEncounter(null); clock.goLive(); setSelected(r.id); go('orbit'); return; }
    if (r?.type === 'conjunction') { startEncounter(r.pair, r.id); return; }
    setRef(r);
  }, [go, clock, startEncounter]);

  const showPass = useCallback((p) => {
    setEncounter(null); setSelected(p.sat.norad_id);
    clock.set(p.aos - 60e3); clock.setRate(10); clock.play();
    go('orbit');
  }, [clock, go]);

  const watchOps = {
    addWatch: async (w) => { const s = await source.addWatch(w); setData((d) => ({ ...d, ...s })); },
    removeWatch: async (id) => { const s = await source.removeWatch(id); setData((d) => ({ ...d, ...s })); },
  };

  const entity = data && ref ? resolve(ref, data) : null;
  const P = data?.briefing ? (POSTURE[data.briefing.posture] || POSTURE.NOMINAL) : null;
  const feeds = data?.briefing?.feeds || [];
  const feedSummary = feeds.length
    ? ['live', 'cached', 'stale', 'offline'].map((s) => [s, feeds.filter((f) => f.status === s).length]).filter(([, n]) => n)
    : [];
  const counts = data ? {
    orbit: data.satellites?.satellites?.length, vulnerabilities: data.cves?.cves?.length,
    threats: data.iocs?.iocs?.length, watchlist: data.hits?.count || undefined,
  } : {};

  return (
    <div className="og-root min-h-screen">
      {!source.live && (
        <div className="bg-og-amber/10 border-b border-og-amber/30 text-og-amber text-xs px-4 py-1.5 text-center"
          style={{ paddingLeft: 'max(16px, env(safe-area-inset-left, 0px))', paddingRight: 'max(16px, env(safe-area-inset-right, 0px))' }}>
          Snapshot preview: real feed data captured {source.snapshot?.taken || ''}, running on the real OSINT console code.
          Close approaches are screened from that catalog. Live data needs the platform running.
        </div>
      )}

      <header className="sticky z-20 bg-og-bg/95 backdrop-blur border-b border-og-line" style={{ top: 'env(safe-area-inset-top, 0px)' }}>
        <div className="flex items-center gap-4 h-14"
          style={{ paddingLeft: 'max(16px, env(safe-area-inset-left, 0px))', paddingRight: 'max(16px, env(safe-area-inset-right, 0px))' }}>
          <a href={source.live ? platformHref : '#briefing'} className="flex items-center gap-2.5 shrink-0" title="NebulaX // OrbitGuard">
            <Mark />
            <span className="hidden sm:block leading-tight">
              <span className="block text-[15px] font-semibold text-og-text tracking-tight">OrbitGuard</span>
              <span className="block og-label text-og-amber" style={{ fontSize: 10 }}>OSINT console</span>
            </span>
          </a>
          <div className="flex-1 flex justify-center min-w-0">{data && <Search data={data} open={open} />}</div>
          <div className="hidden lg:flex items-center gap-4 shrink-0">
            {P && (
              <button onClick={() => go('briefing')} className="flex items-center gap-2 text-sm" title={data.briefing.posture_reason}>
                <span className={`w-2.5 h-2.5 rounded-full ${P.tone.bg}`} />
                <span className="text-og-mute">Posture</span><span className={`font-medium ${P.tone.text}`}>{P.label}</span>
              </button>
            )}
            {feedSummary.length > 0 && (
              <span className="text-xs text-og-mute">
                {feeds.length} feeds · {feedSummary.map(([s, n]) => `${n} ${s}`).join(' · ')}
              </span>
            )}
            {source.reportUrl && (
              <a href={source.reportUrl} target="_blank" rel="noreferrer"
                className="text-sm px-3 h-8 inline-flex items-center border border-og-line2 text-og-dim hover:text-og-text">Export report</a>
            )}
          </div>
        </div>
      </header>

      <div className="lg:flex">
        <nav className="lg:w-56 lg:shrink-0 lg:sticky lg:top-14 lg:h-[calc(100vh-3.5rem)] border-b lg:border-b-0 lg:border-r border-og-line bg-og-bg"
          aria-label="Views">
          <ul className="flex lg:flex-col overflow-x-auto og-scroll lg:py-4 px-2 lg:px-3 gap-0.5">
            {VIEWS.map((v) => (
              <li key={v.id}>
                <a href={`#${v.id}`} onClick={(e) => { e.preventDefault(); go(v.id); }}
                  className={`flex items-center justify-between gap-3 whitespace-nowrap px-3 py-2.5 lg:py-2 text-sm rounded-sm border-b-2 lg:border-b-0 lg:border-l-2
                    ${view === v.id ? 'text-og-text bg-og-panel border-og-amber' : 'text-og-dim border-transparent hover:text-og-text hover:bg-og-panel/60'}`}>
                  {v.label}
                  {counts[v.id] != null && <span className="font-mono text-[11px] text-og-mute tnum">{counts[v.id]}</span>}
                </a>
              </li>
            ))}
          </ul>
          <div className="hidden lg:block px-6 py-4 text-[11px] leading-5 text-og-mute border-t border-og-line">
            Sources: CelesTrak · NVD · CISA KEV · FIRST EPSS · abuse.ch · Launch Library 2 · NOAA SWPC
          </div>
        </nav>

        <main className="flex-1 min-w-0 py-5"
          style={{ paddingLeft: 'max(16px, env(safe-area-inset-left, 0px))', paddingRight: 'max(16px, env(safe-area-inset-right, 0px))' }}>
          {error && !data && (
            <div className="border border-og-crit/40 bg-og-crit/10 p-4 text-sm">
              Couldn't reach the OSINT API ({error}). Start the platform with <span className="font-mono">./scripts/run-scenario.sh</span>
              {' '}or <span className="font-mono">./dev.sh --osint</span>, then reload.
            </div>
          )}
          {data?.errors?.length > 0 && (
            <div className="mb-4 border border-og-high/40 bg-og-high/10 px-4 py-2 text-sm text-og-dim">
              Some panels have no data: {data.errors.join(', ')}. The rest is current.
            </div>
          )}
          {!data && !error && <div className="py-24 text-center text-og-mute">Loading intel…</div>}
          {data && (
            <>
              <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
                <h1 className="text-2xl font-semibold tracking-tight text-og-text">{VIEWS.find((v) => v.id === view)?.label}</h1>
              </div>
              {view === 'briefing' && <BriefingView data={data} open={open} go={go} station={station} />}
              {view === 'orbit' && <OrbitView data={data} open={open} selected={selected} setSelected={setSelected}
                clock={clock} encounter={encounter} station={station}
                setEncounter={(e) => { if (e) startEncounter(e.pair, e.tca); else if (encounter) { setEncounter(null); clock.goLive(); } }} />}
              {view === 'passes' && <PassesView data={data} clock={clock} station={station} setStation={setStation} showOnGlobe={showPass} />}
              {view === 'vulnerabilities' && <VulnView data={data} open={open} />}
              {view === 'threats' && <ThreatView data={data} open={open} />}
              {view === 'environment' && <EnvironmentView data={data} open={open} />}
              {view === 'watchlist' && <WatchView data={data} {...watchOps} />}
              {view === 'frameworks' && <FrameworksView data={data} />}
            </>
          )}
        </main>
      </div>

      <Drawer entity={entity} data={data || {}} open={open} station={station} onClose={() => setRef(null)} />
    </div>
  );
}
