// The OSINT console's views. Each receives the loaded data plus `open(ref)`
// (opens the dossier drawer) and renders one job well.
import React, { useEffect, useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import {
  Section, SevTag, Tag, Empty, EpssBar, cvssTone, fmtDate, relTime, sevOf, POSTURE, CATEGORY, SEGMENT,
  ownerName, offsetLabel, localTime,
} from './fmt';
import { useClock } from './clock';
import { STATIONS, satrecFor, findPasses, dopplerKHz, compass, antennaFor } from './passes';

// The globe is canvas + satellite.js: client only.
const OrbitalGlobe = dynamic(() => import('./OrbitalGlobe'), {
  ssr: false,
  loading: () => <div className="h-full min-h-[300px] grid place-items-center text-sm text-og-mute">Loading orbital view…</div>,
});

const KIND = {
  conjunction: 'Close approach', catalog_conjunction: 'Catalog', exposure: 'Your stack', kev: 'Actively exploited',
  space_weather: 'Space weather', indicator: 'Threat indicator', watch: 'Watchlist', launch: 'Launch',
};

// norad id -> severity, for the globe's pulsing rings.
export function highlightMap(space, own = ['ASTRA-1']) {
  const m = {};
  const rank = { CRITICAL: 3, HIGH: 2, MEDIUM: 1 };
  for (const c of space?.conjunctions || []) {
    const mine = own.includes(c.primary) || own.includes(c.secondary);
    const d = c.miss_distance_km;
    const sev = d < 1 ? 'CRITICAL' : d < 5 ? 'HIGH' : mine && d < 10 ? 'MEDIUM' : null;
    if (!sev) continue;
    for (const id of [c.primary_norad, c.secondary_norad]) {
      if (id != null && (!m[id] || rank[sev] > rank[m[id]])) m[id] = sev;
    }
  }
  return m;
}

export const conjRef = (c) => ({ type: 'conjunction', id: c.tca,
  pair: [c.primary_norad ?? c.primary, c.secondary_norad ?? c.secondary] });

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
  const clickable = item.ref && ['satellite', 'cve', 'indicator', 'asset', 'launch', 'conjunction'].includes(item.ref.type);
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

export function BriefingView({ data, open, go, station }) {
  const [showAll, setShowAll] = useState(false);
  const b = data.briefing;
  if (!b) return <Empty>Briefing unavailable: the core API didn't answer.</Empty>;
  const P = POSTURE[b.posture] || POSTURE.NOMINAL;
  const cves = data.cves?.cves || [];
  const sats = data.satellites?.satellites || [];
  const w = b.space_weather;
  const upcoming = (data.space?.launches || []).filter((l) => new Date(l.net) > new Date())[0];
  const own = b.own_assets || ['ASTRA-1'];
  const close = (data.space?.conjunctions || []).filter((c) => c.miss_distance_km < 10
    && (own.includes(c.primary) || own.includes(c.secondary)));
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
            [`${own[0]} approaches < 10 km`, close.length, 'orbit'],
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
          <OrbitalGlobe satellites={sats} height={400} highlight={highlightMap(data.space)} showLegend={false} station={station}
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
const SPEEDS = [1, 10, 60, 600];

function TimeBar({ clock }) {
  const now = useClock(clock, 250);
  const off = now - Date.now();
  const live = clock.live;
  const btn = 'h-8 px-2.5 text-xs border border-og-line2 text-og-dim hover:text-og-text';
  return (
    <div className="flex flex-wrap items-center gap-2 px-3 py-2.5 border-t border-og-line">
      <button onClick={() => (clock.paused ? clock.play() : clock.pause())} className={`${btn} w-9`}
        aria-label={clock.paused ? 'Play' : 'Pause'}>{clock.paused ? '▶' : '❚❚'}</button>
      <button onClick={() => clock.set(now - 3600e3)} className={btn}>−1 h</button>
      <button onClick={() => clock.set(now + 3600e3)} className={btn}>+1 h</button>
      <div className="flex">
        {SPEEDS.map((r) => (
          <button key={r} onClick={() => { clock.setRate(r); clock.play(); }}
            className={`h-8 px-2 text-xs border -ml-px first:ml-0 font-mono ${clock.rate === r && !clock.paused ? 'border-og-amber text-og-amber bg-og-amber/10 relative' : 'border-og-line2 text-og-dim hover:text-og-text'}`}>
            {r}×
          </button>
        ))}
      </div>
      <input id="og-time" type="range" min={-24 * 60} max={72 * 60} step={1} value={Math.round(off / 60000)}
        onChange={(e) => clock.set(Date.now() + Number(e.target.value) * 60000)}
        className="flex-1 min-w-[160px] accent-[#F0B341]" aria-label="Scrub time, from 24 hours ago to 72 hours ahead" />
      <span className="font-mono text-xs tnum text-og-text">{new Date(now).toISOString().slice(5, 19).replace('T', ' ')} UTC</span>
      <span className={`font-mono text-xs tnum w-16 ${live ? 'text-og-low' : 'text-og-amber'}`}>{live ? 'live' : offsetLabel(off)}</span>
      <button onClick={() => clock.goLive()} disabled={live}
        className={`h-8 px-2.5 text-xs border ${live ? 'border-og-low/40 text-og-low' : 'border-og-amber/60 text-og-amber hover:bg-og-amber/10'}`}>
        ● Live
      </button>
    </div>
  );
}

function findConj(data, enc) {
  return (data.space?.conjunctions || []).find((c) => c.tca === enc.tca
    && [c.primary_norad ?? c.primary, c.secondary_norad ?? c.secondary].join() === enc.pair.join());
}

function EncounterCard({ data, encounter, clock, distance, onExit }) {
  const now = useClock(clock, 250);
  const c = findConj(data, encounter);
  if (!c) return null;
  const tca = new Date(c.tca).getTime();
  const dt = tca - now;
  const ric = c.ric_km || {};
  const sev = c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : 'MEDIUM';
  const mm = (ms) => { const a = Math.abs(ms) / 1000; return `${Math.floor(a / 60)}:${String(Math.floor(a % 60)).padStart(2, '0')}`; };
  return (
    <section className={`bg-og-panel border rounded-sm ${sevOf(sev).ring}`}>
      <div className="px-4 pt-4 pb-3 border-b border-og-line">
        <div className="flex items-center justify-between gap-2">
          <span className="og-label text-og-amber">Encounter</span>
          <button onClick={onExit} className="text-xs text-og-mute hover:text-og-text">Exit ✕</button>
        </div>
        <div className="mt-2 space-y-1 text-sm">
          <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 rounded-full" style={{ background: '#F0B341' }} />
            <span className="text-og-text font-medium truncate">{c.primary}</span><span className="font-mono text-xs text-og-mute ml-auto">{c.primary_norad}</span></div>
          <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 rounded-full" style={{ background: '#FF6B6B' }} />
            <span className="text-og-text font-medium truncate">{c.secondary}</span><span className="font-mono text-xs text-og-mute ml-auto">{c.secondary_norad}</span></div>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-px bg-og-line">
        <div className="bg-og-panel px-4 py-3">
          <div className="text-xs text-og-mute">Separation now</div>
          <div className="font-mono text-2xl tnum text-og-text">{distance != null ? (distance < 100 ? distance.toFixed(2) : Math.round(distance).toLocaleString()) : '—'}<span className="text-sm text-og-dim"> km</span></div>
        </div>
        <div className="bg-og-panel px-4 py-3">
          <div className="text-xs text-og-mute">{dt > 0 ? 'Closest approach in' : 'Since closest approach'}</div>
          <div className={`font-mono text-2xl tnum ${Math.abs(dt) < 60000 ? 'text-og-crit' : 'text-og-text'}`}>{dt > 0 ? 'T−' : 'T+'}{mm(dt)}</div>
        </div>
        <div className="bg-og-panel px-4 py-3">
          <div className="text-xs text-og-mute">Predicted miss</div>
          <div className={`font-mono text-lg tnum ${sevOf(sev).text}`}>{c.miss_distance_km} km</div>
        </div>
        <div className="bg-og-panel px-4 py-3">
          <div className="text-xs text-og-mute">Relative speed</div>
          <div className="font-mono text-lg tnum text-og-text">{c.relative_speed_km_s ?? '—'} km/s</div>
        </div>
      </div>
      {ric.radial != null && (
        <div className="px-4 py-3 border-t border-og-line">
          <div className="text-xs text-og-mute mb-1.5">Miss vector in {c.primary}'s frame</div>
          <div className="grid grid-cols-3 gap-2 text-center">
            {[['Radial', ric.radial], ['In-track', ric.in_track], ['Cross-track', ric.cross_track]].map(([k, v]) => (
              <div key={k} className="bg-og-bg border border-og-line py-1.5">
                <div className="text-[11px] text-og-mute">{k}</div><div className="font-mono text-sm tnum">{v} km</div>
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="flex gap-2 px-4 py-3 border-t border-og-line">
        <button onClick={() => { clock.set(tca - 5 * 60e3); clock.setRate(10); clock.play(); }}
          className="flex-1 h-8 text-xs border border-og-amber/60 text-og-amber hover:bg-og-amber/10">Replay from T−5 min</button>
        <button onClick={() => { clock.set(tca); clock.pause(); }}
          className="flex-1 h-8 text-xs border border-og-line2 text-og-dim hover:text-og-text">Freeze at TCA</button>
      </div>
      <p className="px-4 pb-4 text-[11px] leading-4 text-og-mute">
        Screened from public TLEs: positions carry ~1 km error at epoch, growing by a few km a day, and there's no
        covariance, so no collision probability is claimed. Operators act on Space-Track CDMs.
      </p>
    </section>
  );
}

function ConjRow({ c, onWatch, ownAssets }) {
  const mine = ownAssets.includes(c.primary) || ownAssets.includes(c.secondary);
  const sev = c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : 'MEDIUM';
  return (
    <li>
      <button onClick={() => onWatch(c)} className="w-full text-left px-4 py-2.5 hover:bg-og-raised flex items-center gap-3">
        <span className={`w-1 self-stretch rounded-full ${sevOf(sev).bg}`} />
        <span className="flex-1 min-w-0">
          <span className={`block text-sm truncate ${mine ? 'text-og-amber font-medium' : 'text-og-text'}`}>{c.primary}</span>
          <span className="block text-xs text-og-mute truncate">vs {c.secondary} · {relTime(c.tca)}</span>
        </span>
        <span className="text-right shrink-0">
          <span className="block font-mono text-sm tnum text-og-text">{c.miss_distance_km} km</span>
          <span className="block text-[11px] text-og-amber">Watch ›</span>
        </span>
      </button>
    </li>
  );
}

export function OrbitView({ data, open, selected, setSelected, clock, encounter, setEncounter, station }) {
  const sats = data.satellites?.satellites || [];
  const ownAssets = data.briefing?.own_assets || ['ASTRA-1'];
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('all');
  const [dist, setDist] = useState(null);
  const hl = useMemo(() => highlightMap(data.space, ownAssets), [data.space, ownAssets]);
  const list = useMemo(() => sats.filter((s) => (cat === 'all' || (cat === 'own' ? s.own : s.category === cat))
    && (!q || s.sat_name.toLowerCase().includes(q.toLowerCase()) || String(s.norad_id) === q.trim()
      || ownerName(s.country).toLowerCase().includes(q.toLowerCase()))), [sats, q, cat]);
  const sel = sats.find((s) => s.norad_id === selected);
  const conj = data.space?.conjunctions || [];
  const mine = conj.filter((c) => ownAssets.includes(c.primary) || ownAssets.includes(c.secondary));
  const others = conj.filter((c) => !mine.includes(c) && c.miss_distance_km < 5).slice(0, 8);
  const counts = sats.reduce((m, s) => ({ ...m, [s.category]: (m[s.category] || 0) + 1 }), {});
  const watch = (c) => setEncounter({ pair: conjRef(c).pair, tca: c.tca });
  useEffect(() => { if (!encounter) setDist(null); }, [encounter]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <Section className="xl:col-span-8" pad={false} title={encounter ? 'Encounter replay' : 'Live orbital picture'}
        aside={<span className="text-xs text-og-mute">{sats.length} objects · SGP4 from CelesTrak elements</span>}>
        <OrbitalGlobe satellites={sats} height={600} highlight={hl} clock={clock} station={station}
          selectedId={encounter ? null : selected} pair={encounter?.pair} onPairDistance={setDist}
          onSelect={(s) => { if (encounter) return; setSelected(s ? s.norad_id : null); }} />
        <TimeBar clock={clock} />
      </Section>

      <div className="xl:col-span-4 flex flex-col gap-4 min-w-0">
        {encounter && <EncounterCard data={data} encounter={encounter} clock={clock} distance={dist}
          onExit={() => { setEncounter(null); clock.goLive(); }} />}

        {!encounter && sel && (
          <section className="bg-og-panel border border-og-amber/40 rounded-sm p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="og-label text-og-amber">Selected</div>
                <div className="text-lg font-semibold text-og-text truncate">{sel.sat_name}</div>
                <div className="text-xs text-og-mute">
                  <span className="font-mono">NORAD {sel.norad_id}</span> · {ownerName(sel.country)} · {(CATEGORY[sel.category] || {}).label}
                </div>
              </div>
              <button onClick={() => setSelected(null)} aria-label="Clear selection" className="text-og-mute hover:text-og-text">✕</button>
            </div>
            {sel.elements && (
              <div className="grid grid-cols-3 gap-px bg-og-line border border-og-line mt-3 text-center">
                {[['Incl.', `${sel.elements.inclination_deg}°`], ['Period', `${sel.elements.period_min}m`],
                  ['Alt. km', `${sel.elements.perigee_km}–${sel.elements.apogee_km}`]].map(([k, v]) => (
                  <div key={k} className="bg-og-panel py-2"><div className="text-[11px] text-og-mute">{k}</div>
                    <div className="font-mono text-sm tnum">{v}</div></div>
                ))}
              </div>
            )}
            <button onClick={() => open({ type: 'satellite', id: sel.norad_id })}
              className="mt-3 w-full h-8 text-sm border border-og-line2 text-og-dim hover:text-og-text">Full dossier</button>
          </section>
        )}

        <Section title={`${ownAssets[0]} close approaches`} pad={false}
          aside={<span className="text-xs text-og-mute">next 72 h, under 25 km</span>}>
          {mine.length === 0 ? <Empty>No close approaches in the screening window.</Empty>
            : <ul className="divide-y divide-og-line">{mine.slice(0, 6).map((c) => <ConjRow key={c.tca + c.secondary_norad} c={c} onWatch={watch} ownAssets={ownAssets} />)}</ul>}
        </Section>

        {others.length > 0 && (
          <Section title="Elsewhere in the catalog" pad={false} aside={<span className="text-xs text-og-mute">under 5 km</span>}>
            <ul className="divide-y divide-og-line">{others.map((c) => <ConjRow key={c.tca + c.primary_norad + c.secondary_norad} c={c} onWatch={watch} ownAssets={ownAssets} />)}</ul>
          </Section>
        )}

        <Section title="Catalog" pad={false}>
          <div className="p-3 border-b border-og-line space-y-2">
            <input id="og-cat-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, NORAD ID or operator"
              className="w-full bg-og-bg border border-og-line2 px-3 py-1.5 text-sm text-og-text outline-none focus:border-og-amber" />
            <div className="flex flex-wrap gap-1.5">
              {[['all', 'All', sats.length], ['own', 'Ours', sats.filter((s) => s.own).length], ['payload', 'Payloads', counts.payload],
                ['rocket_body', 'Rocket bodies', counts.rocket_body], ['debris', 'Debris', counts.debris]]
                .filter(([, , n]) => n).map(([k, l, n]) => (
                  <button key={k} onClick={() => setCat(k)}
                    className={`text-xs px-2 py-1 border ${cat === k ? 'border-og-amber text-og-amber bg-og-amber/10' : 'border-og-line2 text-og-dim hover:text-og-text'}`}>
                    {l} <span className="font-mono tnum opacity-70">{n}</span>
                  </button>
                ))}
            </div>
          </div>
          <ul className="max-h-[320px] overflow-y-auto og-scroll divide-y divide-og-line">
            {list.map((s) => (
              <li key={s.norad_id}>
                <button onClick={() => { setEncounter(null); setSelected(s.norad_id); }}
                  className={`w-full text-left px-4 py-2 flex items-center gap-3 hover:bg-og-raised ${selected === s.norad_id ? 'bg-og-raised' : ''}`}>
                  <span className="w-2 h-2 rounded-full shrink-0" style={{ background: s.own ? '#F0B341' : (CATEGORY[s.category] || CATEGORY.payload).hex }} />
                  <span className="flex-1 min-w-0">
                    <span className={`block text-sm truncate ${s.own ? 'text-og-amber' : 'text-og-text'}`}>{s.sat_name}</span>
                    <span className="block text-[11px] text-og-mute truncate">{ownerName(s.country)}{s.satcat?.launch_date ? ` · ${s.satcat.launch_date.slice(0, 4)}` : ''}</span>
                  </span>
                  {hl[s.norad_id] && <SevTag level={hl[s.norad_id]}>Conj.</SevTag>}
                  {s.downlinks && <Tag tone="text-og-low border-og-low/40">RF</Tag>}
                  <span className="font-mono text-xs text-og-mute tnum w-12 text-right">{s.norad_id}</span>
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
        aside={<span className="text-xs text-og-mute">OrbitGuard screening of the catalog, next 72 h · click to replay</span>}>
        <div className="overflow-x-auto og-scroll">
          <table className="w-full text-sm min-w-[860px]">
            <thead>
              <tr className="text-left text-og-mute border-b border-og-line">
                {['Primary', 'Secondary', 'Miss', 'Radial', 'Rel. speed', 'Closest approach (TCA)', 'Altitude'].map((h) => (
                  <th key={h} className="og-label font-semibold px-4 py-2">{h}</th>))}
              </tr>
            </thead>
            <tbody className="divide-y divide-og-line">
              {conj.map((c, i) => {
                const sev = c.miss_distance_km < 1 ? 'CRITICAL' : c.miss_distance_km < 5 ? 'HIGH' : c.miss_distance_km < 25 ? 'MEDIUM' : 'INFO';
                const mine = c.primary === 'ASTRA-1' || c.secondary === 'ASTRA-1';
                return (
                  <tr key={i} onClick={() => open(conjRef(c))} className="cursor-pointer hover:bg-og-raised">
                    <td className={`px-4 py-2.5 ${mine ? 'text-og-amber font-medium' : 'text-og-text'}`}>{c.primary}</td>
                    <td className="px-4 py-2.5 text-og-dim">{c.secondary}</td>
                    <td className="px-4 py-2.5"><span className={`font-mono tnum ${sevOf(sev).text}`}>{c.miss_distance_km} km</span></td>
                    <td className="px-4 py-2.5 font-mono text-xs tnum text-og-dim">{c.ric_km ? `${Math.abs(c.ric_km.radial)} km` : '—'}</td>
                    <td className="px-4 py-2.5 font-mono text-xs tnum text-og-dim">{c.relative_speed_km_s != null ? `${c.relative_speed_km_s} km/s` : '—'}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-og-dim whitespace-nowrap">{fmtDate(c.tca)} <span className="text-og-mute">({relTime(c.tca)})</span></td>
                    <td className="px-4 py-2.5 font-mono text-xs tnum text-og-dim">{c.altitude_km != null ? `${Math.round(c.altitude_km)} km` : '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {conj.length === 0 && <Empty>No close approaches in the screening window.</Empty>}
        </div>
        <p className="px-4 py-3 border-t border-og-line text-xs text-og-mute">
          Screening on public TLEs, like CelesTrak SOCRATES: ~1 km position error at epoch, growing a few km a day, and no
          covariance, so no collision probability. Watch the radial component: a small radial gap leaves the least margin for error.
        </p>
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

// ---------------------------------------------------------------- Pass planner
function SkyPlot({ track = [], size = 200 }) {
  const c = size / 2, R = size / 2 - 14;
  const pt = (az, el) => {
    const r = R * (1 - el / 90), a = (az - 90) * Math.PI / 180;
    return [c + r * Math.cos(a), c + r * Math.sin(a)];
  };
  const d = track.map((p, i) => `${i ? 'L' : 'M'}${pt(p.az, p.el).map((v) => v.toFixed(1)).join(' ')}`).join(' ');
  const last = track[track.length - 1];
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="w-full max-w-[220px] h-auto" role="img" aria-label="Sky track of the pass: azimuth and elevation">
      {[0, 30, 60].map((el) => <circle key={el} cx={c} cy={c} r={R * (1 - el / 90)} fill="none" stroke="#283345" />)}
      <line x1={c} y1={c - R} x2={c} y2={c + R} stroke="#1C2533" /><line x1={c - R} y1={c} x2={c + R} y2={c} stroke="#1C2533" />
      {[['N', 0], ['E', 90], ['S', 180], ['W', 270]].map(([k, az]) => {
        const [x, y] = pt(az, -9);
        return <text key={k} x={x} y={y + 4} textAnchor="middle" fontSize="11" fill="#6B778C" fontFamily="IBM Plex Sans, sans-serif">{k}</text>;
      })}
      {d && <path d={d} fill="none" stroke="#F0B341" strokeWidth="2" />}
      {track[0] && <circle cx={pt(track[0].az, track[0].el)[0]} cy={pt(track[0].az, track[0].el)[1]} r="3.5" fill="#45C99A" />}
      {last && <circle cx={pt(last.az, last.el)[0]} cy={pt(last.az, last.el)[1]} r="3.5" fill="#FF5A5F" />}
    </svg>
  );
}

function StationForm({ station, setStation }) {
  const [lat, setLat] = useState(String(station.lat));
  const [lon, setLon] = useState(String(station.lon));
  const [err, setErr] = useState('');
  const apply = (e) => {
    e.preventDefault();
    const la = Number(lat), lo = Number(lon);
    if (!Number.isFinite(la) || la < -90 || la > 90 || !Number.isFinite(lo) || lo < -180 || lo > 180) {
      setErr('Latitude must be −90 to 90 and longitude −180 to 180, in decimal degrees.'); return;
    }
    setErr(''); setStation({ id: 'custom', name: 'My station', lat: la, lon: lo, note: 'Your coordinates' });
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {STATIONS.map((p) => (
          <button key={p.id} onClick={() => { setStation(p); setLat(String(p.lat)); setLon(String(p.lon)); }}
            className={`text-xs px-2.5 py-1 border ${station.id === p.id ? 'border-og-amber text-og-amber bg-og-amber/10' : 'border-og-line2 text-og-dim hover:text-og-text'}`}>{p.name}</button>
        ))}
      </div>
      <form onSubmit={apply} className="grid grid-cols-[1fr_1fr_auto] gap-2">
        <input id="og-st-lat" size={1} value={lat} onChange={(e) => setLat(e.target.value)} inputMode="decimal" aria-label="Latitude"
          className="min-w-0 w-full bg-og-bg border border-og-line2 px-3 py-1.5 text-sm font-mono outline-none focus:border-og-amber" placeholder="Lat" />
        <input id="og-st-lon" size={1} value={lon} onChange={(e) => setLon(e.target.value)} inputMode="decimal" aria-label="Longitude"
          className="min-w-0 w-full bg-og-bg border border-og-line2 px-3 py-1.5 text-sm font-mono outline-none focus:border-og-amber" placeholder="Lon" />
        <button type="submit" className="px-3 text-sm bg-og-amber text-og-bg font-medium">Use</button>
      </form>
      {err && <p className="text-xs text-og-crit">{err}</p>}
      <p className="text-xs text-og-mute">{station.name}: {station.lat.toFixed(2)}°, {station.lon.toFixed(2)}°. {station.note}. Stored only in this browser.</p>
    </div>
  );
}

export function PassesView({ data, clock, station, setStation, showOnGlobe }) {
  const [mask, setMask] = useState(10);
  const [pick, setPick] = useState(null);
  const sats = (data.satellites?.satellites || []).filter((s) => s.downlinks || s.own);
  const start = useMemo(() => Math.floor(Date.now() / 60000) * 60000, []);
  const passes = useMemo(() => {
    const out = [];
    for (const s of sats) {
      const rec = satrecFor(s);
      if (!rec) continue;
      for (const p of findPasses(rec, station, start, 48, mask)) out.push({ ...p, sat: s });
    }
    return out.sort((a, b) => a.aos - b.aos);
  }, [sats, station, start, mask]);
  const sel = pick != null ? passes[pick] : passes.find((p) => p.sat.downlinks);
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <div className="xl:col-span-4 flex flex-col gap-4 min-w-0">
        <Section title="Ground station"><StationForm station={station} setStation={setStation} />
          <div className="flex items-center gap-2 mt-3 text-xs text-og-dim">
            Elevation mask
            {[0, 10, 20].map((m) => (
              <button key={m} onClick={() => setMask(m)}
                className={`px-2 py-0.5 border font-mono ${mask === m ? 'border-og-amber text-og-amber' : 'border-og-line2 text-og-dim'}`}>{m}°</button>
            ))}
          </div>
        </Section>
        {sel && (
          <Section title="Pass detail">
            <div className="text-sm font-medium text-og-text">{sel.sat.sat_name}</div>
            <div className="text-xs text-og-mute mb-2">{localTime(sel.aos)} local · {Math.round(sel.durationS / 60)} min · max {Math.round(sel.maxEl)}°</div>
            <div className="flex justify-center"><SkyPlot track={sel.track} /></div>
            <div className="flex justify-between text-xs text-og-dim mt-1">
              <span><span className="inline-block w-2 h-2 rounded-full bg-og-low mr-1" />Rise {compass(sel.azAos)} {Math.round(sel.azAos)}°</span>
              <span><span className="inline-block w-2 h-2 rounded-full bg-og-crit mr-1" />Set {compass(sel.azLos)} {Math.round(sel.azLos)}°</span>
            </div>
            {(sel.sat.downlinks || []).map((d) => (
              <div key={d.mhz} className="mt-3 border-t border-og-line pt-2 text-xs">
                <div className="flex justify-between"><span className="font-mono text-og-text">{d.mhz.toFixed(3)} MHz</span><span className="text-og-dim">{d.mode}</span></div>
                <div className="text-og-mute">{d.what}</div>
                <div className="text-og-mute">Doppler up to ±{dopplerKHz(d.mhz, sel.maxRangeRateKmS).toFixed(1)} kHz · {antennaFor(d.mhz)}</div>
              </div>
            ))}
            <button onClick={() => showOnGlobe(sel)} className="mt-3 w-full h-8 text-sm border border-og-amber/60 text-og-amber hover:bg-og-amber/10">Play this pass on the globe</button>
          </Section>
        )}
      </div>

      <Section className="xl:col-span-8" title="Passes in the next 48 hours" pad={false}
        aside={<span className="text-xs text-og-mute">{passes.length} passes over {station.name}</span>}>
        <div className="overflow-x-auto og-scroll">
          <table className="w-full text-sm min-w-[720px]">
            <thead>
              <tr className="text-left text-og-mute border-b border-og-line">
                {['Rise (local)', 'Satellite', 'Max elev.', 'Duration', 'Direction', 'Downlink'].map((h) => (
                  <th key={h} className="og-label font-semibold px-4 py-2">{h}</th>))}
              </tr>
            </thead>
            <tbody className="divide-y divide-og-line">
              {passes.map((p, i) => (
                <tr key={i} onClick={() => setPick(i)} className={`cursor-pointer hover:bg-og-raised ${sel === p ? 'bg-og-raised' : ''}`}>
                  <td className="px-4 py-2.5 whitespace-nowrap"><div className="text-og-text">{localTime(p.aos)}</div>
                    <div className="font-mono text-[11px] text-og-mute">{relTime(new Date(p.aos).toISOString())}</div></td>
                  <td className={`px-4 py-2.5 ${p.sat.own ? 'text-og-amber' : 'text-og-text'}`}>{p.sat.sat_name}</td>
                  <td className="px-4 py-2.5">
                    <span className="inline-flex items-center gap-2 w-28">
                      <span className="flex-1 h-1 bg-og-line2 rounded-full overflow-hidden"><span className={`block h-full ${p.maxEl >= 45 ? 'bg-og-low' : p.maxEl >= 25 ? 'bg-og-med' : 'bg-og-info'}`} style={{ width: `${(p.maxEl / 90) * 100}%` }} /></span>
                      <span className="font-mono text-xs tnum w-8 text-right">{Math.round(p.maxEl)}°</span>
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs tnum text-og-dim">{Math.round(p.durationS / 60)} min</td>
                  <td className="px-4 py-2.5 text-xs text-og-dim whitespace-nowrap">{compass(p.azAos)} → {compass(p.azLos)}</td>
                  <td className="px-4 py-2.5 text-xs">
                    {p.sat.downlinks ? <span className="font-mono text-og-low">{p.sat.downlinks[0].mhz.toFixed(3)} MHz</span>
                      : <span className="text-og-mute">Range telemetry (simulated)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {passes.length === 0 && <Empty>No passes above {mask}° in the next 48 hours.</Empty>}
        </div>
        <div className="px-4 py-3 border-t border-og-line text-xs text-og-dim leading-5 grid sm:grid-cols-2 gap-3">
          <p><span className="text-og-text font-medium">RTL-SDR V4</span> tunes 500 kHz–1.766 GHz, so every downlink here is in range.
            Passes above ~30° give the cleanest signal. Decode Meteor LRPT imagery with SatDump; listen to ISS and SO-50 FM in SDR++.</p>
          <p>Receive-only. Listening to amateur and weather-satellite downlinks is legal in most countries; transmitting to a
            repeater needs an amateur licence. Times are from TLEs a few days old, so allow a minute either side.</p>
        </div>
      </Section>
    </div>
  );
}
