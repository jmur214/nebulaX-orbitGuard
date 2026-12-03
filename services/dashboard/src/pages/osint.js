import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import axios from 'axios';
import { Panel, Tile, SevBadge, Empty, Loading, Meter, fmtTime, fmtRel } from '../components/osint/ui';

// ---------------------------------------------------------------------------
// OSINT TOOL — a standalone space + cyber situational-awareness console.
// Distinct surface, same platform: it reads the OSINT subset of the shared
// event bus through the /osint/* API. No auth gate — it's a tool.
// ---------------------------------------------------------------------------

const TABS = [
  { id: 'overview', label: 'OVERVIEW' },
  { id: 'satellites', label: 'SATELLITES' },
  { id: 'cves', label: 'CVE / KEV' },
  { id: 'iocs', label: 'INDICATORS' },
  { id: 'space', label: 'SPACE SA' },
  { id: 'risk', label: 'RISK' },
  { id: 'frameworks', label: 'FRAMEWORKS' },
  { id: 'lookup', label: 'LOOKUP' },
  { id: 'watchlist', label: 'WATCHLIST' },
];

const api = (path, params) => axios.get(`/api/proxy${path}`, { params }).then(r => r.data);

export default function OsintTool() {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [view, setView] = useState({ loading: true, data: null });
  const [hitCount, setHitCount] = useState(0);
  const [updated, setUpdated] = useState(null);

  // Headline tiles + watchlist alert count: always current, drives the header.
  const loadHeader = useCallback(async () => {
    try {
      const [o, h] = await Promise.all([
        api('/osint/overview'),
        api('/osint/watchlist/hits').catch(() => ({ count: 0 })),
      ]);
      setOverview(o);
      setHitCount(h.count || 0);
      setUpdated(new Date());
    } catch (e) { /* keep last good */ }
  }, []);

  const ENDPOINT = {
    overview: () => api('/osint/overview'),
    satellites: () => api('/osint/satellites', { limit: 500 }),
    cves: () => api('/osint/cves', { limit: 200 }),
    iocs: () => api('/osint/iocs', { limit: 300 }),
    space: () => api('/osint/space'),
    risk: () => api('/osint/risk'),
    frameworks: () => api('/osint/frameworks'),
    watchlist: () => api('/osint/watchlist'),
  };

  // Each view gets ONLY its own endpoint's data. `view.tab` tags which tab the
  // data belongs to, so a view never renders the previous tab's shape while the
  // next fetch is in flight (that mismatch would crash a view, e.g. the
  // overview's `.satellites` object reaching the satellites table).
  const loadView = useCallback(async (which) => {
    if (which === 'lookup') return;
    try {
      const data = await ENDPOINT[which]();
      setView({ tab: which, loading: false, data });
    } catch (e) {
      setView({ tab: which, loading: false, data: null, error: true });
    }
  }, []);

  useEffect(() => { loadHeader(); const i = setInterval(loadHeader, 10000); return () => clearInterval(i); }, [loadHeader]);
  useEffect(() => {
    setView({ tab, loading: true, data: null });   // show Loading until this tab's own data lands
    loadView(tab);
    const i = setInterval(() => loadView(tab), 10000);
    return () => clearInterval(i);
  }, [tab, loadView]);

  // Only hand a view its matching data; otherwise it's still loading.
  const viewState = view.tab === tab ? view : { loading: true, data: null };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-200 font-mono">
      {/* HEADER */}
      <header className="border-b border-amber-900/30 bg-slate-950/90 sticky top-0 z-20 backdrop-blur">
        <div className="max-w-screen-2xl mx-auto px-5 py-3 flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-4">
            <Link href="/" className="text-slate-600 hover:text-slate-400 text-xs">&larr;</Link>
            <div>
              <h1 className="text-xl font-black tracking-tight text-amber-400">
                ORBITGUARD <span className="text-slate-500">OSINT</span>
              </h1>
              <p className="text-[10px] text-slate-500 tracking-[0.3em] uppercase">Space &times; Cyber Situational Awareness</p>
            </div>
          </div>
          <div className="flex items-center gap-4 text-[11px]">
            {hitCount > 0 && (
              <button onClick={() => setTab('watchlist')} className="px-3 py-1 bg-red-950/40 border border-red-900/60 text-red-400 animate-pulse">
                ▲ {hitCount} WATCHLIST ALERT{hitCount === 1 ? '' : 'S'}
              </button>
            )}
            <a href="/api/proxy/osint/report" target="_blank" rel="noreferrer"
               className="px-3 py-1 border border-amber-900/50 text-amber-500 hover:bg-amber-950/30">
              EXPORT REPORT
            </a>
            <span className="text-slate-600">UPD {updated ? updated.toISOString().slice(11, 19) + 'Z' : '—'}</span>
          </div>
        </div>
        {/* TABS */}
        <nav className="max-w-screen-2xl mx-auto px-5 flex gap-1 overflow-x-auto">
          {TABS.map(t => (
            <button key={t.id} onClick={() => setTab(t.id)}
              className={`px-3 py-2 text-[11px] tracking-wider whitespace-nowrap border-b-2 transition-colors ${
                tab === t.id ? 'border-amber-500 text-amber-400' : 'border-transparent text-slate-500 hover:text-slate-300'}`}>
              {t.label}
              {t.id === 'watchlist' && hitCount > 0 && <span className="ml-1 text-red-400">({hitCount})</span>}
            </button>
          ))}
        </nav>
      </header>

      <main className="max-w-screen-2xl mx-auto px-5 py-6">
        {tab === 'overview' && <OverviewView data={overview} onJump={setTab} />}
        {tab === 'satellites' && <SatellitesView state={viewState} />}
        {tab === 'cves' && <CvesView state={viewState} />}
        {tab === 'iocs' && <IocsView state={viewState} />}
        {tab === 'space' && <SpaceView state={viewState} />}
        {tab === 'risk' && <RiskView state={viewState} />}
        {tab === 'frameworks' && <FrameworksView state={viewState} />}
        {tab === 'lookup' && <LookupView />}
        {tab === 'watchlist' && <WatchlistView state={viewState} reload={() => loadView('watchlist')} onHits={setHitCount} />}
      </main>

      <footer className="max-w-screen-2xl mx-auto px-5 py-6 text-[10px] text-slate-700 tracking-widest border-t border-slate-900">
        SOURCES: CELESTRAK · NVD · CISA KEV · FIRST EPSS · ABUSE.CH · LAUNCH LIBRARY 2 · NOAA SWPC · SOCRATES — LIVE WHEN REACHABLE, CACHED OTHERWISE
      </footer>
    </div>
  );
}

// --- OVERVIEW --------------------------------------------------------------
function OverviewView({ data, onJump }) {
  if (!data) return <Loading />;
  const s = data.satellites, c = data.cyber, r = data.rf, sa = data.space_sa;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <Tile label="Satellites tracked" value={s.tracked} accent="text-cyan-400" />
        <Tile label="CVEs in feed" value={c.cves} sub={`${c.critical} critical`} accent="text-amber-400" />
        <Tile label="Actively exploited" value={c.actively_exploited} sub="CISA KEV" accent="text-red-400" />
        <Tile label="Threat indicators" value={c.indicators} accent="text-orange-400" />
        <Tile label="Conjunction warns" value={sa.conjunction_warnings} sub={`${sa.critical_conjunctions} < 1km`} accent={sa.critical_conjunctions ? 'text-red-400' : 'text-emerald-400'} />
        <Tile label="Geomag storm" value={sa.geomagnetic_storm ? 'YES' : 'NO'} sub={sa.kp_index != null ? `Kp ${sa.kp_index}` : ''} accent={sa.geomagnetic_storm ? 'text-red-400' : 'text-emerald-400'} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Panel title="Top CVEs" right={<button onClick={() => onJump('cves')} className="text-[10px] text-amber-600 hover:text-amber-400">ALL &rarr;</button>}>
          {(data.top_cves || []).length === 0 ? <Empty /> : (
            <ul className="space-y-2">
              {data.top_cves.map(c => (
                <li key={c.cve_id} className="flex items-center justify-between gap-2 text-xs">
                  <span className="truncate">
                    <span className="text-amber-300">{c.cve_id}</span>
                    {c.kev && <span className="ml-2 text-[9px] px-1 bg-red-950/50 border border-red-900/60 text-red-400">KEV</span>}
                  </span>
                  <span className="text-slate-500 shrink-0">CVSS {c.cvss ?? '—'}{c.epss != null ? ` · EPSS ${(c.epss * 100).toFixed(0)}%` : ''}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Top indicators" right={<button onClick={() => onJump('iocs')} className="text-[10px] text-amber-600 hover:text-amber-400">ALL &rarr;</button>}>
          {(data.top_indicators || []).length === 0 ? <Empty /> : (
            <ul className="space-y-2">
              {data.top_indicators.map(i => (
                <li key={i.ioc} className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-orange-300 truncate">{i.ioc}</span>
                  <span className="text-slate-500 shrink-0">{i.malware || i.ioc_type || '—'}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Closest approaches" right={<button onClick={() => onJump('space')} className="text-[10px] text-amber-600 hover:text-amber-400">SPACE SA &rarr;</button>}>
          {(data.top_conjunctions || []).length === 0 ? <Empty /> : (
            <ul className="space-y-2">
              {data.top_conjunctions.map((c, idx) => (
                <li key={idx} className="flex items-center justify-between gap-2 text-xs">
                  <span className="truncate">{c.primary} <span className="text-slate-600">/ {c.secondary}</span></span>
                  <span className={`shrink-0 ${c.miss_distance_km < 1 ? 'text-red-400' : 'text-slate-400'}`}>{c.miss_distance_km} km</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {Object.keys(s.by_country || {}).length > 0 && (
        <Panel title="Satellites by country/operator">
          <div className="flex flex-wrap gap-2">
            {Object.entries(s.by_country).map(([k, v]) => (
              <span key={k} className="text-xs px-2 py-1 bg-slate-950 border border-slate-800">
                <span className="text-cyan-400">{k}</span> <span className="text-slate-500">{v}</span>
              </span>
            ))}
          </div>
        </Panel>
      )}
    </div>
  );
}

// --- SATELLITES ------------------------------------------------------------
function SatellitesView({ state }) {
  const [q, setQ] = useState('');
  if (state.loading && !state.data) return <Loading />;
  const sats = Array.isArray(state.data?.satellites) ? state.data.satellites : [];
  const filtered = q ? sats.filter(s => String(s.sat_name).toLowerCase().includes(q.toLowerCase()) || String(s.norad_id) === q) : sats;
  return (
    <Panel title={`Tracked satellites (${filtered.length})`}
      right={<input value={q} onChange={e => setQ(e.target.value)} placeholder="search name / NORAD"
        className="bg-slate-950 border border-slate-800 text-xs px-2 py-1 text-amber-300 outline-none focus:border-amber-700 w-48" />}>
      {filtered.length === 0 ? <Empty /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-slate-500 text-left border-b border-slate-800">
              <th className="py-2 pr-4">NAME</th><th className="pr-4">NORAD</th><th className="pr-4">OP</th>
              <th className="pr-4">LAT</th><th className="pr-4">LNG</th><th>ALT km</th>
            </tr></thead>
            <tbody>
              {filtered.map(s => (
                <tr key={s.sat_name} className="border-b border-slate-900 hover:bg-slate-900/40">
                  <td className="py-1.5 pr-4 text-cyan-300">{s.sat_name}</td>
                  <td className="pr-4 text-slate-400">{s.norad_id ?? '—'}</td>
                  <td className="pr-4 text-slate-400">{s.country}</td>
                  <td className="pr-4 text-slate-500">{s.geo_lat != null ? Number(s.geo_lat).toFixed(2) : '—'}</td>
                  <td className="pr-4 text-slate-500">{s.geo_lng != null ? Number(s.geo_lng).toFixed(2) : '—'}</td>
                  <td className="text-slate-500">{s.geo_alt != null ? Number(s.geo_alt).toFixed(0) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

// --- CVEs ------------------------------------------------------------------
function CvesView({ state }) {
  const [kevOnly, setKevOnly] = useState(false);
  if (state.loading && !state.data) return <Loading />;
  let cves = Array.isArray(state.data?.cves) ? state.data.cves : [];
  if (kevOnly) cves = cves.filter(c => c.kev);
  return (
    <Panel title={`Vulnerabilities (${cves.length}) — prioritised by KEV, then EPSS, then CVSS`}
      right={<label className="text-[11px] text-slate-400 flex items-center gap-1 cursor-pointer">
        <input type="checkbox" checked={kevOnly} onChange={e => setKevOnly(e.target.checked)} /> KEV only</label>}>
      {cves.length === 0 ? <Empty /> : (
        <div className="space-y-2">
          {cves.map(c => (
            <div key={c.cve_id} className="bg-slate-950 border border-slate-800 p-3">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <span className="text-amber-300 font-bold">{c.cve_id}</span>
                  <SevBadge level={c.severity} />
                  {c.kev && <span className="text-[9px] px-1.5 py-0.5 bg-red-950/50 border border-red-900/60 text-red-400 tracking-wider">ACTIVELY EXPLOITED</span>}
                </div>
                <div className="flex items-center gap-4 text-[11px] text-slate-400">
                  <span>CVSS <span className="text-white">{c.cvss ?? '—'}</span></span>
                  {c.epss != null && (
                    <span className="flex items-center gap-2">EPSS <span className="text-white">{(c.epss * 100).toFixed(1)}%</span>
                      <span className="w-16 inline-block"><Meter value={c.epss} color="bg-orange-500" /></span></span>
                  )}
                </div>
              </div>
              {c.description && <p className="text-[11px] text-slate-500 mt-1.5 line-clamp-2">{c.description}</p>}
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

// --- INDICATORS ------------------------------------------------------------
function IocsView({ state }) {
  if (state.loading && !state.data) return <Loading />;
  const iocs = Array.isArray(state.data?.iocs) ? state.data.iocs : [];
  return (
    <Panel title={`Threat indicators (${iocs.length})`}>
      {iocs.length === 0 ? <Empty /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-slate-500 text-left border-b border-slate-800">
              <th className="py-2 pr-4">INDICATOR</th><th className="pr-4">TYPE</th><th className="pr-4">MALWARE</th>
              <th className="pr-4">COUNTRY</th><th>SOURCE</th>
            </tr></thead>
            <tbody>
              {iocs.map(i => (
                <tr key={i.ioc} className="border-b border-slate-900 hover:bg-slate-900/40">
                  <td className="py-1.5 pr-4 text-orange-300 break-all">{i.ioc}</td>
                  <td className="pr-4 text-slate-400">{i.ioc_type || '—'}</td>
                  <td className="pr-4 text-slate-300">{i.malware || '—'}</td>
                  <td className="pr-4 text-slate-500">{i.country || '—'}</td>
                  <td className="text-slate-500">{i.source || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

// --- SPACE SA --------------------------------------------------------------
function SpaceView({ state }) {
  if (state.loading && !state.data) return <Loading />;
  const d = state.data || {};
  const conj = Array.isArray(d.conjunctions) ? d.conjunctions : [], launches = Array.isArray(d.launches) ? d.launches : [], w = d.space_weather;
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <Panel title={`Conjunctions (${conj.length}) — closest first`} className="lg:col-span-2">
        {conj.length === 0 ? <Empty /> : (
          <div className="space-y-2">
            {conj.map((c, i) => (
              <div key={i} className="flex items-center justify-between gap-3 bg-slate-950 border border-slate-800 px-3 py-2 text-xs">
                <div><span className="text-cyan-300">{c.primary}</span> <span className="text-slate-600">vs</span> <span className="text-slate-300">{c.secondary}</span>
                  {c.tca && <div className="text-[10px] text-slate-500">TCA {fmtTime(c.tca)}</div>}</div>
                <div className="text-right">
                  <div className={c.miss_distance_km < 1 ? 'text-red-400 font-bold' : c.miss_distance_km < 5 ? 'text-orange-400' : 'text-slate-300'}>{c.miss_distance_km} km</div>
                  {c.probability != null && <div className="text-[10px] text-slate-500">Pc {c.probability}</div>}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>

      <div className="space-y-6">
        <Panel title="Space weather">
          {!w ? <Empty /> : (
            <div className="space-y-3">
              <Tile label="Planetary Kp" value={w.kp_index ?? '—'} accent={w.geomagnetic_storm ? 'text-red-400' : 'text-emerald-400'}
                sub={w.geomagnetic_storm ? 'GEOMAGNETIC STORM' : 'quiet'} />
              {w.scale && <div className="text-xs text-slate-400">NOAA scale: <span className="text-amber-300">{w.scale}</span></div>}
            </div>
          )}
        </Panel>
        <Panel title={`Upcoming launches (${launches.length})`}>
          {launches.length === 0 ? <Empty /> : (
            <ul className="space-y-2">
              {launches.slice(0, 8).map((l, i) => (
                <li key={i} className="text-xs border-b border-slate-900 pb-1.5">
                  <div className="text-slate-200">{l.name}</div>
                  <div className="flex justify-between text-[10px] text-slate-500">
                    <span>{l.provider || l.pad || ''}</span>
                    <span className="text-amber-500">{fmtRel(l.net)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}

// --- RISK ------------------------------------------------------------------
function RiskView({ state }) {
  if (state.loading && !state.data) return <Loading />;
  const d = state.data || {};
  const env = d.environment || {}, sats = Array.isArray(d.satellites_at_risk) ? d.satellites_at_risk : [];
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Tile label="Geomag storm" value={env.geomagnetic_storm ? 'ACTIVE' : 'quiet'} accent={env.geomagnetic_storm ? 'text-red-400' : 'text-emerald-400'} />
        <Tile label="GNSS interference" value={env.gnss_interference ? 'YES' : 'no'} accent={env.gnss_interference ? 'text-orange-400' : 'text-emerald-400'} />
        <Tile label="Ground-segment KEV" value={env.active_ground_segment_cves ?? 0} accent="text-red-400" sub="exploited CVEs" />
        <Tile label="Environmental risk" value={env.environmental_risk ?? 0} accent="text-amber-400" sub="/ 45" />
      </div>
      <Panel title={`Satellites at risk (${sats.length}) — conjunction × environment`}>
        {sats.length === 0 ? <Empty>NO SATELLITES CURRENTLY AT ELEVATED RISK</Empty> : (
          <div className="space-y-2">
            {sats.map((s, i) => (
              <div key={i} className="bg-slate-950 border border-slate-800 p-3">
                <div className="flex items-center justify-between gap-3 mb-2">
                  <span className="text-cyan-300 text-sm">{s.sat_name} <span className="text-slate-600 text-xs">/ {s.country}</span></span>
                  <div className="flex items-center gap-2"><SevBadge level={s.risk_level} /><span className="text-white text-sm font-bold">{s.risk_score}</span></div>
                </div>
                <Meter value={s.risk_score} max={100} color={s.risk_score > 70 ? 'bg-red-500' : s.risk_score > 45 ? 'bg-orange-500' : 'bg-amber-500'} />
                <div className="text-[11px] text-slate-500 mt-1.5">
                  closest approach <span className={s.closest_conjunction_km < 1 ? 'text-red-400' : 'text-slate-300'}>{s.closest_conjunction_km} km</span>
                  {s.conjunction_with && <span> with {s.conjunction_with}</span>}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}

// --- FRAMEWORKS ------------------------------------------------------------
function FrameworksView({ state }) {
  if (state.loading && !state.data) return <Loading />;
  const d = state.data || {};
  const tactics = Array.isArray(d.sparta) ? d.sparta : [], attack = Array.isArray(d.attack_techniques) ? d.attack_techniques : [];
  return (
    <div className="space-y-6">
      <Panel title={d.framework || 'SPARTA × ATT&CK'}
        right={<span className="text-[11px] text-slate-400">{d.sparta_tactics_observed}/{d.sparta_tactics_total} tactics observed</span>}>
        <p className="text-[11px] text-slate-500 mb-4">{d.note}</p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {tactics.map(t => (
            <div key={t.tactic_id} className={`border p-3 ${t.observed ? 'border-amber-900/60 bg-amber-950/10' : 'border-slate-800 bg-slate-950'}`}>
              <div className="flex items-center justify-between mb-2">
                <span className={`text-xs font-bold ${t.observed ? 'text-amber-400' : 'text-slate-500'}`}>{t.tactic}</span>
                <span className="text-[9px] text-slate-600">{t.tactic_id}</span>
              </div>
              <ul className="space-y-1">
                {t.techniques.map(te => (
                  <li key={te.technique_id} className="flex items-center justify-between text-[11px]">
                    <span className={te.observed ? 'text-slate-200' : 'text-slate-600'}>{te.name}</span>
                    {te.observed ? <span className="text-amber-500">●{te.count}</span> : <span className="text-slate-700">○</span>}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Panel>
      {attack.length > 0 && (
        <Panel title="Observed ATT&CK techniques">
          <div className="flex flex-wrap gap-2">
            {attack.map(a => (
              <span key={a.technique_id} className="text-[11px] px-2 py-1 bg-slate-950 border border-slate-800">
                <span className="text-cyan-400">{a.technique_id}</span> <span className="text-slate-300">{a.name}</span>
                <span className="text-amber-500 ml-1">×{a.count}</span>
                {a.sparta && <span className="text-slate-600 ml-1">→ {a.sparta}</span>}
              </span>
            ))}
          </div>
        </Panel>
      )}
    </div>
  );
}

// --- LOOKUP ----------------------------------------------------------------
function LookupView() {
  const [q, setQ] = useState('');
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const run = async (e) => {
    e?.preventDefault();
    if (!q.trim()) return;
    setBusy(true);
    try { setResult(await api('/osint/lookup', { indicator: q.trim() })); }
    catch { setResult({ error: true }); }
    setBusy(false);
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <Panel title="Indicator lookup">
        <form onSubmit={run} className="flex gap-2">
          <input value={q} onChange={e => setQ(e.target.value)} autoFocus
            placeholder="IP · domain · hash · CVE · satellite name / NORAD"
            className="flex-1 bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-amber-300 outline-none focus:border-amber-700" />
          <button type="submit" className="px-4 py-2 bg-amber-950/40 border border-amber-900/60 text-amber-400 hover:bg-amber-900/40 text-sm">LOOKUP</button>
        </form>
        <p className="text-[11px] text-slate-500 mt-2">Checks the live OSINT intel: threat indicators, the satellite catalog and the CVE feed.</p>
      </Panel>

      {busy && <Loading />}
      {result && !busy && (
        result.error ? <Empty>LOOKUP FAILED</Empty> : (
          <Panel title={`Result — ${result.indicator}`}
            right={result.known_bad
              ? <span className="text-xs text-red-400 font-bold">● KNOWN BAD</span>
              : <span className="text-xs text-emerald-400">○ no adverse intel</span>}>
            {result.match_count === 0 ? <Empty>NO MATCHES IN CURRENT INTEL</Empty> : (
              <div className="space-y-2">
                {result.matches.map((m, i) => (
                  <div key={i} className="bg-slate-950 border border-slate-800 p-3 text-xs">
                    <span className="text-[9px] px-1.5 py-0.5 bg-slate-800 text-amber-400 tracking-wider uppercase">{m.kind}</span>
                    <pre className="mt-2 text-slate-400 whitespace-pre-wrap break-all text-[11px]">{JSON.stringify(
                      Object.fromEntries(Object.entries(m).filter(([k]) => k !== 'kind')), null, 2)}</pre>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        )
      )}
    </div>
  );
}

// --- WATCHLIST -------------------------------------------------------------
function WatchlistView({ state, reload, onHits }) {
  const [type, setType] = useState('ip');
  const [value, setValue] = useState('');
  const [label, setLabel] = useState('');
  const [hits, setHits] = useState({ count: 0, hits: [] });

  const watchlist = Array.isArray(state.data?.watchlist) ? state.data.watchlist : [];

  const loadHits = useCallback(async () => {
    try { const h = await api('/osint/watchlist/hits'); setHits(h); onHits?.(h.count || 0); }
    catch { /* ignore */ }
  }, [onHits]);

  useEffect(() => { loadHits(); const i = setInterval(loadHits, 10000); return () => clearInterval(i); }, [loadHits]);

  const add = async (e) => {
    e.preventDefault();
    if (!value.trim()) return;
    await axios.post('/api/proxy/osint/watchlist', { type, value: value.trim(), label: label.trim() || undefined });
    setValue(''); setLabel('');
    reload(); loadHits();
  };
  const remove = async (id) => { await axios.delete(`/api/proxy/osint/watchlist/${id}`); reload(); loadHits(); };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="space-y-6">
        <Panel title="Add a watch">
          <form onSubmit={add} className="space-y-2">
            <div className="flex gap-2">
              <select value={type} onChange={e => setType(e.target.value)}
                className="bg-slate-950 border border-slate-800 px-2 py-2 text-xs text-amber-300 outline-none">
                <option value="ip">IP / indicator</option>
                <option value="cve">CVE</option>
                <option value="satellite">Satellite</option>
                <option value="keyword">Keyword</option>
              </select>
              <input value={value} onChange={e => setValue(e.target.value)} placeholder="value to watch"
                className="flex-1 bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-amber-300 outline-none focus:border-amber-700" />
            </div>
            <input value={label} onChange={e => setLabel(e.target.value)} placeholder="label (optional)"
              className="w-full bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-300 outline-none focus:border-amber-700" />
            <button type="submit" className="w-full py-2 bg-amber-950/40 border border-amber-900/60 text-amber-400 hover:bg-amber-900/40 text-sm">ADD WATCH</button>
          </form>
        </Panel>

        <Panel title={`Watchlist (${watchlist.length})`}>
          {watchlist.length === 0 ? <Empty>NO WATCHES YET</Empty> : (
            <ul className="space-y-2">
              {watchlist.map(w => (
                <li key={w.id} className="flex items-center justify-between gap-2 bg-slate-950 border border-slate-800 px-3 py-2 text-xs">
                  <span><span className="text-[9px] px-1 bg-slate-800 text-amber-400 uppercase mr-2">{w.type}</span>
                    <span className="text-slate-200">{w.label}</span>
                    {w.label !== w.value && <span className="text-slate-500 ml-1">({w.value})</span>}</span>
                  <button onClick={() => remove(w.id)} className="text-slate-600 hover:text-red-400">✕</button>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <Panel title="Alerts — intel matching your watchlist"
        right={<span className={`text-xs font-bold ${hits.count ? 'text-red-400' : 'text-emerald-400'}`}>{hits.count} ACTIVE</span>}>
        {hits.count === 0 ? <Empty>NO MATCHES — ALL CLEAR</Empty> : (
          <div className="space-y-2">
            {hits.hits.map((h, i) => (
              <div key={i} className="bg-slate-950 border border-red-900/40 p-3">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-xs text-slate-200"><span className="text-amber-400">{h.watch?.label || h.watch?.value}</span></span>
                  <SevBadge level={h.severity} />
                </div>
                <div className="text-[11px] text-red-300">{h.reason}</div>
                <div className="text-[10px] text-slate-600 mt-1">{h.event_type}</div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
