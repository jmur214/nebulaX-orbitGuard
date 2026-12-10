// Data sources for the OSINT console. The UI only talks to this interface, so
// the same components run against the live core API (the dashboard) and a
// frozen snapshot of it (the static preview build).
//
//   load()                  -> { briefing, satellites, cves, iocs, space, risk,
//                                frameworks, watchlist, hits }
//   addWatch({type,value,label}), removeWatch(id) -> updated { watchlist, hits }
//   reportUrl               -> string or null
//   live                    -> true when backed by the running platform

const PATHS = {
  briefing: '/osint/briefing',
  satellites: '/osint/satellites?limit=5000',
  cves: '/osint/cves?limit=1000',
  iocs: '/osint/iocs?limit=2000',
  space: '/osint/space',
  risk: '/osint/risk',
  frameworks: '/osint/frameworks',
  watchlist: '/osint/watchlist',
  hits: '/osint/watchlist/hits',
};

async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
  return r.json();
}

export function apiSource(base = '/api/proxy') {
  const watchState = async () => {
    const [watchlist, hits] = await Promise.all([
      getJSON(base + PATHS.watchlist), getJSON(base + PATHS.hits),
    ]);
    return { watchlist, hits };
  };
  return {
    live: true,
    reportUrl: base + '/osint/report',
    async load() {
      const keys = Object.keys(PATHS);
      // Each panel degrades on its own: one slow or failing endpoint must not
      // blank the whole console.
      const results = await Promise.allSettled(keys.map((k) => getJSON(base + PATHS[k])));
      const out = { errors: [] };
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') out[keys[i]] = r.value;
        else out.errors.push(keys[i]);
      });
      return out;
    },
    async addWatch(w) {
      await getJSON(base + PATHS.watchlist, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(w),
      });
      return watchState();
    },
    async removeWatch(id) {
      await getJSON(`${base}/osint/watchlist/${id}`, { method: 'DELETE' });
      return watchState();
    },
  };
}

// --- Static snapshot ------------------------------------------------------
// Watch matching mirrors services/core/watchlist.py so the preview behaves
// like the real tool when you add a watch.
const RANK = { CRITICAL: 4, HIGH: 3, MEDIUM: 2, LOW: 1, INFO: 0 };

function evaluate(watchlist, data) {
  const hits = [];
  const cves = data.cves?.cves || [];
  const iocs = data.iocs?.iocs || [];
  const conj = data.space?.conjunctions || [];
  for (const w of watchlist) {
    const v = String(w.value || '').trim().toLowerCase();
    if (!v) continue;
    if (w.type === 'satellite') {
      for (const c of conj) {
        if (String(c.primary || '').toLowerCase() === v) {
          const m = c.miss_distance_km;
          hits.push({ watch: w, severity: m < 1 ? 'CRITICAL' : m < 5 ? 'HIGH' : m < 25 ? 'MEDIUM' : 'INFO',
            reason: `close approach ${m} km with ${c.secondary}`, event_type: 'CONJUNCTION' });
        }
      }
    } else if (w.type === 'ip') {
      for (const i of iocs) {
        if (String(i.ioc).toLowerCase() === v) {
          hits.push({ watch: w, severity: 'HIGH', reason: `indicator seen (${i.malware || 'IOC_REPORT'})`, event_type: 'IOC_REPORT' });
        }
      }
    } else if (w.type === 'cve') {
      for (const c of cves) {
        if (String(c.cve_id).toLowerCase() === v) {
          hits.push({ watch: w, severity: c.severity, reason: c.kev ? 'actively exploited (KEV)' : 'in feed', event_type: 'VULN_REPORT' });
        }
      }
    } else if (w.type === 'keyword') {
      for (const c of cves) {
        if (JSON.stringify(c).toLowerCase().includes(v)) {
          hits.push({ watch: w, severity: c.severity, reason: `keyword match in ${c.cve_id}`, event_type: 'VULN_REPORT' });
        }
      }
      for (const i of iocs) {
        if (JSON.stringify(i).toLowerCase().includes(v)) {
          hits.push({ watch: w, severity: 'HIGH', reason: `keyword match in ${i.ioc}`, event_type: 'IOC_REPORT' });
        }
      }
    }
  }
  hits.sort((a, b) => (RANK[b.severity] || 0) - (RANK[a.severity] || 0));
  return { count: hits.length, hits };
}

export function staticSource(snapshot) {
  let watchlist = [...(snapshot.watchlist?.watchlist || [])];
  let nextId = watchlist.reduce((m, w) => Math.max(m, w.id), 0) + 1;
  const state = () => ({ watchlist: { watchlist }, hits: evaluate(watchlist, snapshot) });
  return {
    live: false,
    reportUrl: null,
    snapshot: snapshot.snapshot,
    async load() {
      return { ...snapshot, ...state(), errors: [] };
    },
    async addWatch(w) {
      watchlist = [...watchlist, { id: nextId++, type: w.type, value: w.value, label: w.label || w.value }];
      return state();
    },
    async removeWatch(id) {
      watchlist = watchlist.filter((w) => w.id !== id);
      return state();
    },
  };
}
