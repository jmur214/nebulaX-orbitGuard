// Entity dossier: the slide-over that opens for any satellite, CVE, indicator,
// asset or launch. Everything links back into the console or out to the source.
import React, { useEffect, useState } from 'react';
import { SevTag, Tag, EpssBar, cvssTone, fmtDate, relTime, pct, CATEGORY, SEGMENT } from './fmt';

function Row({ k, children }) {
  return (
    <div className="grid grid-cols-[132px_1fr] gap-3 py-1.5 border-b border-og-line/70 text-sm">
      <dt className="text-og-mute">{k}</dt>
      <dd className="text-og-text min-w-0 break-words">{children ?? '—'}</dd>
    </div>
  );
}

function Out({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noreferrer"
      className="inline-flex items-center gap-1 text-sm text-og-sky hover:text-og-text underline decoration-og-sky/30 underline-offset-4">
      {children}<span aria-hidden>↗</span>
    </a>
  );
}

function CopyBlock({ text }) {
  const [ok, setOk] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setOk(true); setTimeout(() => setOk(false), 1200); }
    catch { /* clipboard refused: the text stays selectable */ }
  };
  return (
    <div className="relative">
      <pre className="font-mono text-[11px] leading-5 text-og-dim bg-og-bg border border-og-line p-3 overflow-x-auto og-scroll select-all">{text}</pre>
      <button onClick={copy} className="absolute top-1.5 right-1.5 text-[11px] px-2 py-0.5 border border-og-line2 text-og-dim hover:text-og-text bg-og-panel">
        {ok ? 'Copied' : 'Copy'}
      </button>
    </div>
  );
}

function SatelliteDossier({ s, data, open }) {
  const el = s.elements || {};
  const conj = (data.space?.conjunctions || []).filter((c) => c.primary === s.sat_name || c.secondary === s.sat_name);
  const cat = CATEGORY[s.category] || CATEGORY.payload;
  return (
    <>
      <div className="flex flex-wrap gap-2 mb-4">
        <Tag tone="border-og-line2" ><span style={{ color: cat.hex }}>{cat.label}</span></Tag>
        {el.regime && <Tag>{el.regime}</Tag>}
        {s.country && s.country !== 'UNK' && <Tag>{s.country}</Tag>}
      </div>
      {conj.length > 0 && (
        <div className="mb-5 space-y-2">
          {conj.map((c, i) => (
            <div key={i} className={`border px-3 py-2 text-sm ${c.miss_distance_km < 1 ? 'border-og-crit/50 bg-og-crit/10' : 'border-og-high/40 bg-og-high/10'}`}>
              <div className="font-medium">Close approach with {c.primary === s.sat_name ? c.secondary : c.primary}</div>
              <div className="text-og-dim text-xs mt-0.5 font-mono tnum">
                {c.miss_distance_km} km · TCA {fmtDate(c.tca)}{c.probability != null ? ` · Pc ${c.probability}` : ''}
              </div>
            </div>
          ))}
        </div>
      )}
      <dl className="mb-5">
        <Row k="NORAD ID"><span className="font-mono">{s.norad_id}</span></Row>
        <Row k="Inclination"><span className="font-mono tnum">{el.inclination_deg != null ? `${el.inclination_deg}°` : '—'}</span></Row>
        <Row k="Period"><span className="font-mono tnum">{el.period_min != null ? `${el.period_min} min` : '—'}</span></Row>
        <Row k="Perigee / apogee"><span className="font-mono tnum">{el.perigee_km != null ? `${el.perigee_km} / ${el.apogee_km} km` : '—'}</span></Row>
        <Row k="Eccentricity"><span className="font-mono tnum">{el.eccentricity ?? '—'}</span></Row>
        <Row k="Sub-point (feed)">
          <span className="font-mono tnum">
            {s.geo_lat != null ? `${Number(s.geo_lat).toFixed(2)}°, ${Number(s.geo_lng).toFixed(2)}° · ${Math.round(s.geo_alt)} km` : '—'}
          </span>
        </Row>
      </dl>
      {s.tle && (<><div className="og-label text-og-mute mb-2">Two-line element set</div><CopyBlock text={`${s.sat_name}\n${s.tle.line1}\n${s.tle.line2}`} /></>)}
      <div className="flex flex-wrap gap-4 mt-5">
        <Out href={`https://celestrak.org/satcat/table-satcat.php?CATNR=${s.norad_id}`}>CelesTrak SATCAT</Out>
        <Out href={`https://www.n2yo.com/satellite/?s=${s.norad_id}`}>N2YO live track</Out>
      </div>
      <button onClick={() => open({ type: 'focus', id: s.norad_id })}
        className="mt-5 w-full py-2 text-sm border border-og-amber/50 text-og-amber hover:bg-og-amber/10">Show on globe</button>
    </>
  );
}

function CveDossier({ c }) {
  const seg = SEGMENT[c.segment] || SEGMENT.general;
  return (
    <>
      <div className="flex flex-wrap gap-2 mb-4">
        <SevTag level={c.severity} />
        {c.kev && <SevTag level="CRITICAL">Actively exploited</SevTag>}
        <Tag tone={seg.tone}>{seg.label}</Tag>
        {c.exposure?.map((a) => <Tag key={a} tone="text-og-amber border-og-amber/50">Runs here: {a}</Tag>)}
      </div>
      <p className="text-sm leading-6 text-og-text mb-5">{c.description || 'No description in the feed.'}</p>
      <dl className="mb-5">
        <Row k="CVSS"><span className={`font-mono tnum font-semibold ${cvssTone(c.cvss)}`}>{c.cvss ?? '—'}</span></Row>
        <Row k="Vector"><span className="font-mono text-xs break-all">{c.cvss_vector || '—'}</span></Row>
        <Row k="EPSS (30-day)"><div className="max-w-[220px]"><EpssBar value={c.epss} /></div></Row>
        <Row k="Published">{fmtDate(c.published, false)}</Row>
        {c.kev && <Row k="KEV product">{c.kev_product}</Row>}
        {c.kev && <Row k="Added to KEV">{fmtDate(c.kev_date_added, false)}</Row>}
        {c.kev && <Row k="Ransomware use">{c.kev_ransomware || 'Unknown'}</Row>}
      </dl>
      {c.exposure?.length > 0 && (
        <p className="text-xs text-og-dim border-l-2 border-og-amber/60 pl-3 mb-5">
          Matched to your inventory by product name. Versions aren't inventoried, so confirm which hosts run an affected version.
        </p>
      )}
      <div className="flex flex-wrap gap-4">
        <Out href={`https://nvd.nist.gov/vuln/detail/${c.cve_id}`}>NVD</Out>
        {c.kev && <Out href="https://www.cisa.gov/known-exploited-vulnerabilities-catalog">CISA KEV</Out>}
        <Out href={`https://api.first.org/data/v1/epss?cve=${c.cve_id}`}>FIRST EPSS</Out>
      </div>
    </>
  );
}

function IocDossier({ i }) {
  const online = i.status === 'online';
  return (
    <>
      <div className="flex flex-wrap gap-2 mb-4">
        <SevTag level={online ? 'HIGH' : 'INFO'}>{online ? 'C2 online' : `C2 ${i.status || 'unknown'}`}</SevTag>
        {i.malware && <Tag>{i.malware}</Tag>}
      </div>
      <dl className="mb-5">
        <Row k="Indicator"><span className="font-mono">{i.ioc}{i.port ? `:${i.port}` : ''}</span></Row>
        <Row k="Type">{i.ioc_type}</Row>
        <Row k="Hosting">{i.as_name || '—'}</Row>
        <Row k="Hostname"><span className="font-mono text-xs break-all">{i.hostname || '—'}</span></Row>
        <Row k="Country">{i.country || '—'}</Row>
        <Row k="First seen">{fmtDate(i.first_seen)}</Row>
        <Row k="Last online">{fmtDate(i.last_online, false)}</Row>
        <Row k="Source">{i.source}</Row>
      </dl>
      <p className="text-xs text-og-dim border-l-2 border-og-sky/50 pl-3 mb-5">
        Read-only intel: nothing in this platform contacts or probes the indicator. Block it at the perimeter and search
        egress logs for connections to it.
      </p>
      <div className="flex flex-wrap gap-4">
        {i.ioc_type === 'ip' && <Out href={`https://feodotracker.abuse.ch/browse/host/${i.ioc}/`}>Feodo Tracker</Out>}
        {i.ioc_type === 'ip' && <Out href={`https://www.abuseipdb.com/check/${i.ioc}`}>AbuseIPDB</Out>}
      </div>
    </>
  );
}

function AssetDossier({ a, data, open }) {
  const list = (data.cves?.cves || []).filter((c) => c.exposure?.includes(a.asset));
  const inv = (data.briefing?.inventory || []).find((x) => x.asset === a.asset);
  return (
    <>
      <p className="text-sm text-og-dim mb-4">{inv?.role || 'Inventory asset'}. {list.length} known CVE{list.length === 1 ? '' : 's'} in the feed name this product.</p>
      <div className="divide-y divide-og-line border border-og-line">
        {list.map((c) => (
          <button key={c.cve_id} onClick={() => open({ type: 'cve', id: c.cve_id })}
            className="w-full text-left px-3 py-2.5 hover:bg-og-raised flex items-center gap-3">
            <span className="font-mono text-sm text-og-text w-36 shrink-0">{c.cve_id}</span>
            <span className="flex-1 min-w-0"><EpssBar value={c.epss} /></span>
            {c.kev ? <SevTag level="CRITICAL">KEV</SevTag> : <span className={`font-mono text-xs w-10 text-right ${cvssTone(c.cvss)}`}>{c.cvss ?? '—'}</span>}
          </button>
        ))}
      </div>
      <p className="text-xs text-og-dim border-l-2 border-og-amber/60 pl-3 mt-5">
        Matched by product name only. Add versions to the inventory to turn this into a confirmed exposure list.
      </p>
    </>
  );
}

function LaunchDossier({ l }) {
  return (
    <dl>
      <Row k="Provider">{l.provider}</Row>
      <Row k="Mission">{l.mission}</Row>
      <Row k="NET (no earlier than)"><span className="font-mono tnum">{fmtDate(l.net)}</span> <span className="text-og-mute">({relTime(l.net)})</span></Row>
      <Row k="Status">{l.status}</Row>
      <Row k="Pad">{l.pad}</Row>
      <Row k="Location">{l.location}</Row>
      <Row k="Source">{l.source}</Row>
    </dl>
  );
}

export function resolve(ref, data) {
  if (!ref) return null;
  const { type, id } = ref;
  if (type === 'satellite') {
    const s = (data.satellites?.satellites || []).find((x) => x.norad_id === id || x.sat_name === id);
    return s ? { type, title: s.sat_name, eyebrow: 'Satellite', body: s } : { type: 'missing', title: id, eyebrow: 'Satellite' };
  }
  if (type === 'cve') {
    const c = (data.cves?.cves || []).find((x) => x.cve_id === id);
    return c && { type, title: c.cve_id, eyebrow: c.kev_product || 'Vulnerability', body: c };
  }
  if (type === 'indicator') {
    const i = (data.iocs?.iocs || []).find((x) => x.ioc === id);
    return i && { type, title: i.ioc, eyebrow: 'Threat indicator', body: i };
  }
  if (type === 'asset') return { type, title: id, eyebrow: 'Your stack', body: { asset: id } };
  if (type === 'launch') {
    const l = (data.space?.launches || []).find((x) => x.name === id);
    return l && { type, title: l.name, eyebrow: 'Launch', body: l };
  }
  return null;
}

export default function Drawer({ entity, data, onClose, open }) {
  useEffect(() => {
    const k = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, [onClose]);
  if (!entity) return null;
  return (
    <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label={entity.title}>
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <aside className="absolute right-0 top-0 h-full w-full sm:w-[460px] bg-og-panel border-l border-og-line2 shadow-2xl flex flex-col animate-og-in"
        style={{ paddingTop: 'env(safe-area-inset-top, 0px)', paddingRight: 'env(safe-area-inset-right, 0px)' }}>
        <header className="flex items-start justify-between gap-4 px-5 pt-5 pb-4 border-b border-og-line">
          <div className="min-w-0">
            <div className="og-label text-og-amber mb-1">{entity.eyebrow}</div>
            <h2 className="text-xl font-semibold text-og-text break-words">{entity.title}</h2>
          </div>
          <button onClick={onClose} aria-label="Close" className="shrink-0 w-8 h-8 border border-og-line2 text-og-dim hover:text-og-text">✕</button>
        </header>
        <div className="flex-1 overflow-y-auto og-scroll px-5 py-5">
          {entity.type === 'satellite' && <SatelliteDossier s={entity.body} data={data} open={open} />}
          {entity.type === 'cve' && <CveDossier c={entity.body} />}
          {entity.type === 'indicator' && <IocDossier i={entity.body} />}
          {entity.type === 'asset' && <AssetDossier a={entity.body} data={data} open={open} />}
          {entity.type === 'launch' && <LaunchDossier l={entity.body} />}
          {entity.type === 'missing' && (
            <p className="text-sm text-og-dim">
              {entity.title} isn't in the tracked catalog, so there's no orbit to show. Close-approach data names it,
              but its TLE isn't in the current CelesTrak group.
            </p>
          )}
        </div>
      </aside>
    </div>
  );
}

export { pct };
