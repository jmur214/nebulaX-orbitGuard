// The OSINT console's views. Each receives the loaded data plus `open(ref)`
// (opens the dossier drawer) and renders one job well.
import React, { useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import {
  Section, SevTag, Tag, Empty, EpssBar, cvssTone, fmtDate, relTime, sevOf, POSTURE, CATEGORY, SEGMENT,
} from './fmt';

// The globe is canvas + satellite.js: client only.
const OrbitalGlobe = dynamic(() => import('./OrbitalGlobe'), {
  ssr: false,
  loading: () => <div className="h-full min-h-[300px] grid place-items-center text-sm text-og-mute">Loading orbital view…</div>,
});

const KIND = {
  conjunction: 'Close approach', exposure: 'Your stack', kev: 'Actively exploited',
  space_weather: 'Space weather', indicator: 'Threat indicator', watch: 'Watchlist', launch: 'Launch',
};

function highlightMap(space) {
  const m = {};
  for (const c of space?.conjunctions || []) {
    const sev = c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : null;
    if (!sev) continue;
    for (const n of [c.primary, c.secondary]) if (n && (!m[n] || sev === 'CRITICAL')) m[n] = sev;
  }
  return m;
}

// --------------------------------------------------------------------- Briefing
function FeedList({ feeds = [] }) {
  const dot = { live: 'bg-og-low', cached: 'bg-og-amber', stale: 'bg-og-high', offline: 'bg-og-line2' };
  const word = { live: 'Live', cached: 'Cached', stale: 'Stale', offline: 'No data' };
  return (
    <ul className="divide-y divide-og-line">
      {feeds.map((f) => (
        <li key={f.id} className="flex items-center gap-3 py-2">
          <span className={`w-2 h-2 rounded-full shrink-0 ${dot[f.status] || 'bg-og-line2'}`} />
          <span className="min-w-0 flex-1">
            <span className="block text-sm text-og-text truncate">{f.label}</span>
            <span className="block text-xs text-og-mute truncate">{f.source}</span>
          </span>
          <span className="text-right shrink-0">
            <span className="block text-xs text-og-dim">{word[f.status]}</span>
            <span className="block font-mono text-[11px] text-og-mute tnum">{f.count ? f.count.toLocaleString() : ''}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function AttentionItem({ item, open }) {
  const s = sevOf(item.severity);
  const clickable = item.ref && ['satellite', 'cve', 'indicator', 'asset', 'launch'].includes(item.ref.type);
  const Tagname = clickable ? 'button' : 'div';
  return (
    <li>
      <Tagname onClick={clickable ? () => open(item.ref) : undefined}
        className={`w-full text-left flex gap-3 px-4 py-3 ${clickable ? 'hover:bg-og-raised' : ''}`}>
        <span className={`w-1 self-stretch rounded-full ${s.bg}`} aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2 mb-0.5">
            <span className={`og-label ${s.text}`} style={{ fontSize: 10 }}>{item.severity}</span>
            <span className="og-label text-og-mute" style={{ fontSize: 10 }}>{KIND[item.kind] || item.kind}</span>
          </span>
          <span className="block text-[15px] font-medium text-og-text leading-snug">{item.title}</span>
          <span className="block text-sm text-og-dim leading-snug mt-0.5">{item.detail}</span>
        </span>
        {clickable && <span className="self-center text-og-mute" aria-hidden>›</span>}
      </Tagname>
    </li>
  );
}

function KpSpark({ history = [] }) {
  if (!history.length) return null;
  const w = 220, h = 44, bw = w / history.length;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-11" preserveAspectRatio="none" aria-hidden>
      <line x1="0" x2={w} y1={h - (5 / 9) * h} y2={h - (5 / 9) * h} stroke="#FF9A3D" strokeDasharray="3 3" strokeOpacity=".5" />
      {history.map((p, i) => {
        const bh = Math.max(1.5, (p.kp / 9) * h);
        const c = p.kp >= 7 ? '#FF5A5F' : p.kp >= 5 ? '#FF9A3D' : p.kp >= 4 ? '#F2CB4C' : '#45C99A';
        return <rect key={i} x={i * bw + 1} y={h - bh} width={bw - 2} height={bh} fill={c} opacity=".85" />;
      })}
    </svg>
  );
}

export function BriefingView({ data, open, go }) {
  const [showAll, setShowAll] = useState(false);
  const b = data.briefing;
  if (!b) return <Empty>Briefing unavailable: the core API didn't answer.</Empty>;
  const P = POSTURE[b.posture] || POSTURE.NOMINAL;
  const cves = data.cves?.cves || [];
  const sats = data.satellites?.satellites || [];
  const w = b.space_weather;
  const upcoming = (data.space?.launches || []).filter((l) => new Date(l.net) > new Date())[0];
  const close = (data.space?.conjunctions || []).filter((c) => c.miss_distance_km < 5);
  const inventory = (b.inventory || []).map((a) => {
    const list = cves.filter((c) => c.exposure?.includes(a.asset));
    return { ...a, n: list.length, kev: list.filter((c) => c.kev).length };
  });
  const LIMIT = 7;
  const items = showAll ? b.attention : b.attention.slice(0, LIMIT);
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      {/* Posture */}
      <section className={`xl:col-span-8 bg-og-panel border rounded-sm flex flex-col ${P.tone.ring}`}>
        <div className="p-5 sm:p-6 pb-4">
          <div className="og-label text-og-mute">Overall posture</div>
          <div className="flex flex-wrap items-end gap-x-5 gap-y-2 mt-1">
            <p className={`text-5xl sm:text-6xl font-semibold tracking-tight leading-none ${P.tone.text}`}>{P.label}</p>
            <div className="flex flex-wrap gap-2 pb-1">
              {b.counts.critical > 0 && <SevTag level="CRITICAL">{b.counts.critical} critical</SevTag>}
              {b.counts.high > 0 && <SevTag level="HIGH">{b.counts.high} high</SevTag>}
              <Tag>{b.counts.total} items</Tag>
            </div>
          </div>
          <p className="mt-3 text-base text-og-dim max-w-3xl leading-relaxed">{b.posture_reason}</p>
        </div>
        <div className="mt-auto grid grid-cols-2 lg:grid-cols-4 gap-px bg-og-line border-t border-og-line">
          {[
            ['Objects tracked', sats.length.toLocaleString(), 'orbit'],
            ['CVEs in feed', cves.length, 'vulnerabilities'],
            ['Actively exploited', cves.filter((c) => c.kev).length, 'vulnerabilities'],
            ['Close approaches < 5 km', close.length, 'environment'],
          ].map(([k, v, to]) => (
            <button key={k} onClick={() => go(to)} className="bg-og-panel hover:bg-og-raised text-left px-5 py-3">
              <div className="text-xs text-og-mute">{k}</div>
              <div className="font-mono text-2xl text-og-text tnum mt-0.5">{v}</div>
            </button>
          ))}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-px bg-og-line border-t border-og-line">
          <button onClick={() => go('environment')} className="bg-og-panel hover:bg-og-raised text-left px-5 py-4">
            <div className="flex items-baseline justify-between gap-3">
              <span className="og-label text-og-mute">Geomagnetic activity</span>
              <span className="text-xs text-og-mute">storm line Kp 5</span>
            </div>
            <div className="flex items-end gap-4 mt-1">
              <div className="shrink-0">
                <span className="font-mono text-3xl text-og-text tnum">{w?.kp_index ?? '—'}</span>
                <span className="ml-1.5 text-sm text-og-dim">Kp · {w?.geomagnetic_storm ? 'storm' : 'quiet'}</span>
              </div>
              <div className="flex-1 min-w-0"><KpSpark history={w?.history} /></div>
            </div>
          </button>
          <button onClick={() => upcoming && open({ type: 'launch', id: upcoming.name })} className="bg-og-panel hover:bg-og-raised text-left px-5 py-4">
            <div className="og-label text-og-mute">Next launch</div>
            {upcoming ? (
              <div className="flex items-end justify-between gap-3 mt-1">
                <div className="min-w-0">
                  <div className="text-[15px] font-medium text-og-text truncate">{upcoming.name.split(' | ')[1] || upcoming.name}</div>
                  <div className="text-xs text-og-dim truncate">{upcoming.name.split(' | ')[0]} · {upcoming.provider}</div>
                </div>
                <div className="font-mono text-og-amber tnum shrink-0">{relTime(upcoming.net)}</div>
              </div>
            ) : <div className="text-sm text-og-mute mt-1">No launch after now in the manifest.</div>}
          </button>
        </div>
      </section>

      <Section title="Feed health" className="xl:col-span-4" aside={<span className="text-xs text-og-mute">{fmtDate(b.generated_at)}</span>}>
        <FeedList feeds={b.feeds} />
      </Section>

      {/* Attention queue */}
      <Section title="Needs attention" className="xl:col-span-7" pad={false}
        aside={<span className="text-xs text-og-mute">Ranked across space and cyber</span>}>
        {b.attention.length === 0
          ? <Empty>Nothing needs attention in the current intel.</Empty>
          : (
            <>
              <ul className="divide-y divide-og-line">{items.map((i, k) => <AttentionItem key={k} item={i} open={open} />)}</ul>
              {b.attention.length > LIMIT && (
                <button onClick={() => setShowAll((x) => !x)}
                  className="w-full border-t border-og-line py-2.5 text-sm text-og-amber hover:bg-og-raised">
                  {showAll ? 'Show fewer' : `Show all ${b.attention.length} items`}
                </button>
              )}
            </>
          )}
      </Section>

      <div className="xl:col-span-5 flex flex-col gap-4 min-w-0">
        <Section title="Orbit now" pad={false}
          aside={<button onClick={() => go('orbit')} className="text-xs text-og-amber hover:text-og-text">Open orbit view ›</button>}>
          <OrbitalGlobe satellites={sats} height={400} highlight={highlightMap(data.space)} showLegend={false}
            onSelect={(s) => s && open({ type: 'satellite', id: s.norad_id })} />
        </Section>
        <Section title="Your stack" pad={false}
          aside={<span className="text-xs text-og-mute">Known CVEs naming software you run</span>}>
          <ul className="divide-y divide-og-line">
            {inventory.map((a) => (
              <li key={a.asset}>
                <button onClick={() => open({ type: 'asset', id: a.asset })} className="w-full text-left px-4 py-2.5 hover:bg-og-raised flex items-center gap-3">
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm text-og-text">{a.asset}</span>
                    <span className="block text-xs text-og-mute truncate">{a.role}</span>
                  </span>
                  {a.kev > 0 && <SevTag level="CRITICAL">{a.kev} KEV</SevTag>}
                  <span className="font-mono text-sm tnum text-og-text w-16 text-right">{a.n} CVE{a.n === 1 ? '' : 's'}</span>
                  <span className="text-og-mute" aria-hidden>›</span>
                </button>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------ Orbit
export function OrbitView({ data, open, selected, setSelected }) {
  const sats = data.satellites?.satellites || [];
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('all');
  const hl = useMemo(() => highlightMap(data.space), [data.space]);
  const list = useMemo(() => sats.filter((s) => (cat === 'all' || s.category === cat)
    && (!q || s.sat_name.toLowerCase().includes(q.toLowerCase()) || String(s.norad_id) === q.trim())), [sats, q, cat]);
  const sel = sats.find((s) => s.norad_id === selected);
  const conj = (data.space?.conjunctions || []).filter((c) => c.miss_distance_km < 25);
  const counts = sats.reduce((m, s) => ({ ...m, [s.category]: (m[s.category] || 0) + 1 }), {});
  const findSat = (name) => sats.find((s) => s.sat_name === name);
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <Section className="xl:col-span-8" pad={false} title="Live orbital picture"
        aside={<span className="text-xs text-og-mute">{sats.length} objects propagated from CelesTrak elements</span>}>
        <OrbitalGlobe satellites={sats} height={620} highlight={hl} selectedId={selected}
          onSelect={(s) => setSelected(s ? s.norad_id : null)} />
      </Section>

      <div className="xl:col-span-4 flex flex-col gap-4 min-w-0">
        {sel && (
          <section className="bg-og-panel border border-og-amber/40 rounded-sm p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="og-label text-og-amber">Selected</div>
                <div className="text-lg font-semibold text-og-text truncate">{sel.sat_name}</div>
                <div className="font-mono text-xs text-og-mute">NORAD {sel.norad_id} · {(CATEGORY[sel.category] || {}).label}</div>
              </div>
              <button onClick={() => setSelected(null)} aria-label="Clear selection" className="text-og-mute hover:text-og-text">✕</button>
            </div>
            {sel.elements && (
              <div className="grid grid-cols-3 gap-px bg-og-line border border-og-line mt-3 text-center">
                {[['Incl.', `${sel.elements.inclination_deg}°`], ['Period', `${sel.elements.period_min}m`],
                  ['Alt.', `${sel.elements.perigee_km}–${sel.elements.apogee_km}`]].map(([k, v]) => (
                  <div key={k} className="bg-og-panel py-2"><div className="text-[11px] text-og-mute">{k}</div>
                    <div className="font-mono text-sm tnum">{v}</div></div>
                ))}
              </div>
            )}
            <button onClick={() => open({ type: 'satellite', id: sel.norad_id })}
              className="mt-3 w-full py-1.5 text-sm border border-og-line2 text-og-dim hover:text-og-text">Full dossier</button>
          </section>
        )}

        <Section title="Close approaches" pad={false}>
          {conj.length === 0 ? <Empty>No close approaches under 25 km.</Empty> : (
            <ul className="divide-y divide-og-line">
              {conj.map((c, i) => {
                const s = findSat(c.primary);
                return (
                  <li key={i}>
                    <button className="w-full text-left px-4 py-2.5 hover:bg-og-raised flex items-center gap-3"
                      onClick={() => (s ? setSelected(s.norad_id) : open({ type: 'satellite', id: c.primary }))}>
                      <span className={`w-1 self-stretch rounded-full ${sevOf(c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : 'MEDIUM').bg}`} />
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm text-og-text truncate">{c.primary}</span>
                        <span className="block text-xs text-og-mute truncate">vs {c.secondary}</span>
                      </span>
                      <span className="font-mono text-sm tnum text-og-text">{c.miss_distance_km} km</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>

        <Section title="Catalog" pad={false} className="flex-1 min-h-0">
          <div className="p-3 border-b border-og-line space-y-2">
            <input id="og-cat-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or NORAD ID"
              className="w-full bg-og-bg border border-og-line2 px-3 py-1.5 text-sm text-og-text outline-none focus:border-og-amber" />
            <div className="flex flex-wrap gap-1.5">
              {[['all', 'All', sats.length], ['payload', 'Payloads', counts.payload], ['rocket_body', 'Rocket bodies', counts.rocket_body], ['debris', 'Debris', counts.debris]]
                .filter(([, , n]) => n).map(([k, l, n]) => (
                  <button key={k} onClick={() => setCat(k)}
                    className={`text-xs px-2 py-1 border ${cat === k ? 'border-og-amber text-og-amber bg-og-amber/10' : 'border-og-line2 text-og-dim hover:text-og-text'}`}>
                    {l} <span className="font-mono tnum opacity-70">{n}</span>
                  </button>
                ))}
            </div>
          </div>
          <ul className="max-h-[360px] overflow-y-auto og-scroll divide-y divide-og-line">
            {list.map((s) => (
              <li key={s.norad_id}>
                <button onClick={() => setSelected(s.norad_id)}
                  className={`w-full text-left px-4 py-2 flex items-center gap-3 hover:bg-og-raised ${selected === s.norad_id ? 'bg-og-raised' : ''}`}>
                  <span className="w-2 h-2 rounded-full shrink-0" style={{ background: (CATEGORY[s.category] || CATEGORY.payload).hex }} />
                  <span className="flex-1 min-w-0 text-sm text-og-text truncate">{s.sat_name}</span>
                  {hl[s.sat_name] && <SevTag level={hl[s.sat_name]}>Conj.</SevTag>}
                  <span className="font-mono text-xs text-og-mute tnum w-14 text-right">{s.norad_id}</span>
                </button>
              </li>
            ))}
            {list.length === 0 && <li><Empty>No objects match.</Empty></li>}
          </ul>
        </Section>
      </div>
    </div>
  );
}

// -------------------------------------------------------------- Vulnerabilities
const VFILTERS = [
  ['all', 'All'], ['stack', 'In your stack'], ['kev', 'Actively exploited'], ['space', 'Space segment'], ['ground', 'Ground segment'],
];

export function VulnView({ data, open }) {
  const all = data.cves?.cves || [];
  const [f, setF] = useState('all');
  const [q, setQ] = useState('');
  const [sort, setSort] = useState('priority');
  const rows = useMemo(() => {
    let r = all.filter((c) => (f === 'all' ? true : f === 'stack' ? c.exposure?.length : f === 'kev' ? c.kev : c.segment === f));
    if (q) {
      const ql = q.toLowerCase();
      r = r.filter((c) => `${c.cve_id} ${c.kev_product || ''} ${c.description || ''}`.toLowerCase().includes(ql));
    }
    const by = {
      priority: () => 0,
      epss: (a, b) => (b.epss || 0) - (a.epss || 0),
      cvss: (a, b) => (b.cvss || 0) - (a.cvss || 0),
      newest: (a, b) => String(b.published || '').localeCompare(String(a.published || '')),
    }[sort];
    return sort === 'priority' ? r : [...r].sort(by);
  }, [all, f, q, sort]);
  const n = (fn) => all.filter(fn).length;
  const stats = [
    ['In feed', all.length], ['Actively exploited (KEV)', n((c) => c.kev)],
    ['Space-segment software', n((c) => c.segment === 'space')], ['Name software you run', n((c) => c.exposure?.length)],
  ];
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-px bg-og-line border border-og-line">
        {stats.map(([k, v]) => (
          <div key={k} className="bg-og-panel px-4 py-3">
            <div className="text-xs text-og-mute">{k}</div>
            <div className="font-mono text-2xl tnum text-og-text">{v}</div>
          </div>
        ))}
      </div>
      <Section pad={false} title="Vulnerabilities"
        aside={<span className="hidden sm:inline text-xs text-og-mute">NVD · CISA KEV · FIRST EPSS — prioritised exploited first, then exploit probability</span>}>
        <div className="flex flex-wrap items-center gap-2 p-3 border-b border-og-line">
          {VFILTERS.map(([k, l]) => (
            <button key={k} onClick={() => setF(k)}
              className={`text-xs px-2.5 py-1 border ${f === k ? 'border-og-amber text-og-amber bg-og-amber/10' : 'border-og-line2 text-og-dim hover:text-og-text'}`}>{l}</button>
          ))}
          <span className="flex-1" />
          <input id="og-vuln-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="CVE, product, keyword"
            className="w-full sm:w-56 bg-og-bg border border-og-line2 px-3 py-1.5 text-sm outline-none focus:border-og-amber" />
          <select id="og-vuln-sort" value={sort} onChange={(e) => setSort(e.target.value)}
            className="bg-og-bg border border-og-line2 px-2 py-1.5 text-sm text-og-dim outline-none">
            <option value="priority">Sort: priority</option><option value="epss">Sort: EPSS</option>
            <option value="cvss">Sort: CVSS</option><option value="newest">Sort: newest</option>
          </select>
        </div>
        <div className="overflow-x-auto og-scroll">
          <table className="w-full text-sm min-w-[860px]">
            <thead>
              <tr className="text-left text-og-mute border-b border-og-line">
                <th className="og-label font-semibold px-4 py-2 w-[170px]">CVE</th>
                <th className="og-label font-semibold py-2">Affected</th>
                <th className="og-label font-semibold py-2 w-[150px]">Segment</th>
                <th className="og-label font-semibold py-2 w-[170px]">EPSS</th>
                <th className="og-label font-semibold py-2 w-[60px] text-right">CVSS</th>
                <th className="og-label font-semibold py-2 px-4 w-[100px]">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-og-line">
              {rows.map((c) => (
                <tr key={c.cve_id} onClick={() => open({ type: 'cve', id: c.cve_id })} className="cursor-pointer hover:bg-og-raised">
                  <td className="px-4 py-2.5 font-mono text-og-text whitespace-nowrap">{c.cve_id}</td>
                  <td className="py-2.5 pr-4 max-w-0">
                    <div className="truncate text-og-text">{c.kev_product || (c.description || '').split(/[.,;]/)[0]}</div>
                    {c.exposure?.length > 0 && <div className="text-xs text-og-amber truncate">Runs here: {c.exposure.join(', ')}</div>}
                  </td>
                  <td className="py-2.5"><Tag tone={(SEGMENT[c.segment] || SEGMENT.general).tone}>{(SEGMENT[c.segment] || SEGMENT.general).label}</Tag></td>
                  <td className="py-2.5 pr-4"><EpssBar value={c.epss} /></td>
                  <td className={`py-2.5 text-right font-mono tnum ${cvssTone(c.cvss)}`}>{c.cvss ?? '—'}</td>
                  <td className="py-2.5 px-4">{c.kev ? <SevTag level="CRITICAL">KEV</SevTag> : <span className="text-xs text-og-mute">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <Empty>No CVEs match this filter.</Empty>}
        </div>
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------------- Threats
export function ThreatView({ data, open }) {
  const rows = data.iocs?.iocs || [];
  return (
    <div className="space-y-4">
      <p className="text-sm text-og-dim max-w-3xl">
        Botnet command-and-control servers from abuse.ch Feodo Tracker. The public list is short right now; set a free
        <span className="font-mono text-og-text"> THREATFOX_API_KEY</span> on the indicator feed for broader coverage
        (domains, URLs, hashes).
      </p>
      <Section pad={false} title={`Threat indicators (${rows.length})`}>
        <div className="overflow-x-auto og-scroll">
          <table className="w-full text-sm min-w-[760px]">
            <thead>
              <tr className="text-left text-og-mute border-b border-og-line">
                {['Status', 'Indicator', 'Malware', 'Hosting', 'Country', 'First seen', 'Last online'].map((h) => (
                  <th key={h} className="og-label font-semibold px-4 py-2">{h}</th>))}
              </tr>
            </thead>
            <tbody className="divide-y divide-og-line">
              {rows.map((i) => (
                <tr key={i.ioc} onClick={() => open({ type: 'indicator', id: i.ioc })} className="cursor-pointer hover:bg-og-raised">
                  <td className="px-4 py-2.5">
                    <span className="inline-flex items-center gap-2 text-xs">
                      <span className={`w-2 h-2 rounded-full ${i.status === 'online' ? 'bg-og-crit animate-og-pulse' : 'bg-og-line2'}`} />
                      <span className={i.status === 'online' ? 'text-og-crit' : 'text-og-mute'}>{i.status || 'unknown'}</span>
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-og-text whitespace-nowrap">{i.ioc}{i.port ? <span className="text-og-mute">:{i.port}</span> : ''}</td>
                  <td className="px-4 py-2.5 text-og-text">{i.malware || '—'}</td>
                  <td className="px-4 py-2.5 text-og-dim truncate max-w-[220px]">{i.as_name || '—'}</td>
                  <td className="px-4 py-2.5 text-og-dim">{i.country || '—'}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-og-dim whitespace-nowrap">{fmtDate(i.first_seen, false)}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-og-dim whitespace-nowrap">{fmtDate(i.last_online, false)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <Empty>No indicators in the feed.</Empty>}
        </div>
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------ Environment
const GSCALE = [[9, 'G5 Extreme'], [8, 'G4 Severe'], [7, 'G3 Strong'], [6, 'G2 Moderate'], [5, 'G1 Minor'], [4, 'Active'], [0, 'Quiet']];
const gscale = (kp) => (GSCALE.find(([t]) => kp >= t) || [0, 'Quiet'])[1];

function KpChart({ history = [] }) {
  if (!history.length) return <Empty>No K-index readings.</Empty>;
  const W = 640, H = 210, padL = 28, padT = 12, padB = 24, cw = W - padL, ch = H - padB - padT, bw = cw / history.length;
  const y = (kp) => padT + ch - (kp / 9) * ch;
  const days = [];
  history.forEach((p, i) => {
    const d = String(p.time).slice(0, 10);
    const last = days[days.length - 1];
    if ((!last || last.d !== d) && (!last || (i - last.i) * bw > 48)) days.push({ d, i });
  });
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="Planetary K-index, last readings">
      {[0, 3, 5, 7, 9].map((k) => (
        <g key={k}>
          <line x1={padL} x2={W} y1={y(k)} y2={y(k)} stroke={k === 5 ? '#FF9A3D' : '#1C2533'} strokeDasharray={k === 5 ? '4 4' : ''} />
          <text x={padL - 8} y={y(k) + 4} textAnchor="end" fontSize="11" fill="#6B778C" fontFamily="IBM Plex Mono, monospace">{k}</text>
        </g>
      ))}
      <text x={W - 4} y={y(5) - 6} textAnchor="end" fontSize="11" fill="#FF9A3D" fontFamily="IBM Plex Sans, sans-serif">Storm threshold (G1)</text>
      {history.map((p, i) => {
        const c = p.kp >= 7 ? '#FF5A5F' : p.kp >= 5 ? '#FF9A3D' : p.kp >= 4 ? '#F2CB4C' : '#45C99A';
        return (
          <rect key={i} x={padL + i * bw + 1.5} y={y(p.kp)} width={bw - 3} height={Math.max(1, padT + ch - y(p.kp))} fill={c} opacity=".9">
            <title>{`${p.time} UTC · Kp ${p.kp}`}</title>
          </rect>
        );
      })}
      {days.map(({ d, i }) => (
        <text key={d} x={padL + i * bw + 2} y={H - 6} fontSize="11" fill="#6B778C" fontFamily="IBM Plex Mono, monospace">{d.slice(5)}</text>
      ))}
    </svg>
  );
}

export function EnvironmentView({ data, open }) {
  const w = data.briefing?.space_weather || data.space?.space_weather;
  const launches = data.space?.launches || [];
  const conj = data.space?.conjunctions || [];
  const now = new Date();
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <Section className="xl:col-span-7" title="Geomagnetic activity"
        aside={<span className="text-xs text-og-mute">NOAA SWPC planetary K-index, 3-hourly</span>}>
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 mb-4">
          <div><span className="font-mono text-4xl tnum text-og-text">{w?.kp_index ?? '—'}</span>
            <span className="ml-2 text-og-dim">Kp now</span></div>
          <div className={`text-lg font-medium ${w?.kp_index >= 5 ? 'text-og-high' : 'text-og-low'}`}>{w ? gscale(w.kp_index) : ''}</div>
          <div className="text-xs text-og-mute">reading {fmtDate(w?.time)}</div>
        </div>
        <KpChart history={w?.history} />
        <p className="text-sm text-og-dim mt-4 leading-relaxed max-w-2xl">
          Kp 5 and above is a geomagnetic storm. Storms degrade GNSS accuracy and HF links, raise drag on low-orbit
          objects (shifting predicted positions and close approaches) and can upset spacecraft electronics.
        </p>
      </Section>

      <Section className="xl:col-span-5" title="Launch manifest" pad={false}
        aside={<span className="text-xs text-og-mute">Launch Library 2</span>}>
        <ul className="divide-y divide-og-line">
          {launches.map((l) => {
            const past = new Date(l.net) < now;
            const [vehicle, mission] = String(l.name).split(' | ');
            return (
              <li key={l.name}>
                <button onClick={() => open({ type: 'launch', id: l.name })}
                  className={`w-full text-left px-4 py-2.5 hover:bg-og-raised flex gap-3 ${past ? 'opacity-60' : ''}`}>
                  <span className="font-mono text-xs text-og-dim w-[88px] shrink-0 pt-0.5 tnum">{fmtDate(l.net, false)}</span>
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm text-og-text truncate">{mission || vehicle}</span>
                    <span className="block text-xs text-og-mute truncate">{mission ? vehicle : ''} · {l.location || l.pad}</span>
                  </span>
                  <span className="text-right shrink-0">
                    <span className="block text-xs text-og-dim">{l.status}</span>
                    <span className={`block font-mono text-xs tnum ${past ? 'text-og-mute' : 'text-og-amber'}`}>{relTime(l.net)}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </Section>

      <Section className="xl:col-span-12" title="Close approaches" pad={false}
        aside={<span className="text-xs text-og-mute">Screened conjunctions, closest first</span>}>
        <div className="overflow-x-auto og-scroll">
          <table className="w-full text-sm min-w-[720px]">
            <thead>
              <tr className="text-left text-og-mute border-b border-og-line">
                {['Primary', 'Secondary', 'Miss distance', 'Closest approach (TCA)', 'Collision prob.', 'Source'].map((h) => (
                  <th key={h} className="og-label font-semibold px-4 py-2">{h}</th>))}
              </tr>
            </thead>
            <tbody className="divide-y divide-og-line">
              {conj.map((c, i) => {
                const sev = c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : c.miss_distance_km < 25 ? 'MEDIUM' : 'INFO';
                return (
                  <tr key={i} onClick={() => open({ type: 'satellite', id: c.primary })} className="cursor-pointer hover:bg-og-raised">
                    <td className="px-4 py-2.5 text-og-text">{c.primary}</td>
                    <td className="px-4 py-2.5 text-og-dim">{c.secondary}</td>
                    <td className="px-4 py-2.5"><span className={`font-mono tnum ${sevOf(sev).text}`}>{c.miss_distance_km} km</span></td>
                    <td className="px-4 py-2.5 font-mono text-xs text-og-dim">{fmtDate(c.tca)}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-og-dim">{c.probability ?? '—'}</td>
                    <td className="px-4 py-2.5 text-xs text-og-mute">{c.source}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {conj.length === 0 && <Empty>No screened conjunctions.</Empty>}
        </div>
      </Section>
    </div>
  );
}

// -------------------------------------------------------------------- Watchlist
export function WatchView({ data, addWatch, removeWatch }) {
  const list = data.watchlist?.watchlist || [];
  const hits = data.hits?.hits || [];
  const [type, setType] = useState('keyword');
  const [value, setValue] = useState('');
  const [label, setLabel] = useState('');
  const submit = async (e) => {
    e.preventDefault();
    if (!value.trim()) return;
    await addWatch({ type, value: value.trim(), label: label.trim() || undefined });
    setValue(''); setLabel('');
  };
  const hint = { keyword: 'e.g. OpenSSH, Fortinet, GNSS', ip: 'e.g. 50.16.16.211', cve: 'e.g. CVE-2025-25371', satellite: 'e.g. ISS (ZARYA)' };
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <div className="xl:col-span-5 flex flex-col gap-4">
        <Section title="Add a watch">
          <form onSubmit={submit} className="space-y-3">
            <div className="grid grid-cols-[130px_1fr] gap-2">
              <select id="og-watch-type" value={type} onChange={(e) => setType(e.target.value)}
                className="bg-og-bg border border-og-line2 px-2 py-2 text-sm text-og-text outline-none">
                <option value="keyword">Keyword</option><option value="ip">IP / indicator</option>
                <option value="cve">CVE</option><option value="satellite">Satellite</option>
              </select>
              <input id="og-watch-value" value={value} onChange={(e) => setValue(e.target.value)} placeholder={hint[type]}
                className="bg-og-bg border border-og-line2 px-3 py-2 text-sm outline-none focus:border-og-amber" />
            </div>
            <input id="og-watch-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Label (optional)"
              className="w-full bg-og-bg border border-og-line2 px-3 py-2 text-sm outline-none focus:border-og-amber" />
            <button type="submit" className="w-full py-2 text-sm font-medium bg-og-amber text-og-bg hover:brightness-110">Add watch</button>
          </form>
        </Section>
        <Section title={`Watching (${list.length})`} pad={false}>
          {list.length === 0 ? <Empty>No watches yet.</Empty> : (
            <ul className="divide-y divide-og-line">
              {list.map((w) => (
                <li key={w.id} className="flex items-center gap-3 px-4 py-2.5">
                  <Tag>{w.type}</Tag>
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm text-og-text truncate">{w.label}</span>
                    {w.label !== w.value && <span className="block font-mono text-xs text-og-mute truncate">{w.value}</span>}
                  </span>
                  <button onClick={() => removeWatch(w.id)} className="text-xs text-og-mute hover:text-og-crit">Remove</button>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
      <Section className="xl:col-span-7" title="Matches in current intel" pad={false}
        aside={<span className={`text-xs ${hits.length ? 'text-og-high' : 'text-og-low'}`}>{hits.length} match{hits.length === 1 ? '' : 'es'}</span>}>
        {hits.length === 0 ? <Empty>Nothing in the current intel matches your watches.</Empty> : (
          <ul className="divide-y divide-og-line">
            {hits.map((h, i) => (
              <li key={i} className="flex gap-3 px-4 py-3">
                <span className={`w-1 self-stretch rounded-full ${sevOf(h.severity).bg}`} />
                <span className="flex-1 min-w-0">
                  <span className="flex items-center gap-2"><SevTag level={h.severity} /><span className="text-xs text-og-mute">{h.event_type}</span></span>
                  <span className="block text-sm text-og-text mt-1">{h.watch?.label || h.watch?.value}</span>
                  <span className="block text-sm text-og-dim">{h.reason}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------- Frameworks
export function FrameworksView({ data }) {
  const fw = data.frameworks;
  if (!fw) return <Empty>Framework coverage unavailable.</Empty>;
  const observed = fw.sparta_tactics_observed || 0;
  return (
    <div className="space-y-4">
      <div className="bg-og-panel border border-og-line rounded-sm p-5">
        <div className="og-label text-og-mute">{fw.framework}</div>
        <div className="flex items-baseline gap-3 mt-1">
          <span className="font-mono text-4xl tnum text-og-text">{observed}/{fw.sparta_tactics_total}</span>
          <span className="text-og-dim">SPARTA tactics observed</span>
        </div>
        <p className="text-sm text-og-dim mt-3 max-w-3xl">
          {observed === 0
            ? 'No adversary techniques observed yet. This matrix fills from Range activity: run the wargame and red-team techniques are mapped onto the Aerospace Corporation SPARTA space-attack framework via an ATT&CK crosswalk.'
            : `Observed ATT&CK techniques mapped onto SPARTA. ${fw.note}`}
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
        {(fw.sparta || []).map((t) => (
          <div key={t.tactic_id} className={`border rounded-sm p-4 ${t.observed ? 'border-og-amber/50 bg-og-amber/5' : 'border-og-line bg-og-panel'}`}>
            <div className="flex items-baseline justify-between gap-2 mb-2">
              <span className={`font-medium ${t.observed ? 'text-og-amber' : 'text-og-text'}`}>{t.tactic}</span>
              <span className="font-mono text-[11px] text-og-mute">{t.tactic_id}</span>
            </div>
            {t.techniques.length === 0 ? <div className="text-xs text-og-mute">No techniques in the curated subset.</div> : (
              <ul className="space-y-1">
                {t.techniques.map((te) => (
                  <li key={te.technique_id} className="flex items-center justify-between gap-2 text-sm">
                    <span className={te.observed ? 'text-og-text' : 'text-og-mute'}>{te.name}</span>
                    <span className="font-mono text-[11px] text-og-mute shrink-0">{te.observed ? `×${te.count}` : te.technique_id}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
