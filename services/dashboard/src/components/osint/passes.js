// Pass prediction for a ground station, in the browser (SGP4 via satellite.js).
// Used by the pass planner (what can my RTL-SDR hear?) and satellite dossiers.
import * as satellite from 'satellite.js';

const D2R = Math.PI / 180;
const C_KM_S = 299792.458;

export const STATIONS = [
  { id: 'gs1', name: 'Astra GS-1 (Madrid)', lat: 40.43, lon: -3.7, note: "The Range's ground station" },
  { id: 'svalbard', name: 'Svalbard (SvalSat)', lat: 78.23, lon: 15.41, note: 'High-latitude: sees most polar passes' },
];

export function satrecFor(sat) {
  if (!sat?.tle?.line1) return null;
  try {
    const s = satellite.twoline2satrec(sat.tle.line1, sat.tle.line2);
    return s.error ? null : s;
  } catch { return null; }
}

export function lookAngles(satrec, date, obs) {
  const pv = satellite.propagate(satrec, date);
  if (!pv || !pv.position) return null;
  const ecf = satellite.eciToEcf(pv.position, satellite.gstime(date));
  const la = satellite.ecfToLookAngles(
    { latitude: obs.lat * D2R, longitude: obs.lon * D2R, height: (obs.altKm || 0) }, ecf);
  return { el: la.elevation / D2R, az: ((la.azimuth / D2R) + 360) % 360, range: la.rangeSat };
}

const interp = (a, b, mask) => a.t + ((mask - a.el) / (b.el - a.el)) * (b.t - a.t);

/** Complete passes above `maskDeg` in the window, earliest first. */
export function findPasses(satrec, obs, start, hours = 48, maskDeg = 10, stepS = 20) {
  const out = [];
  let cur = null;
  let prev = null;
  const t0 = start instanceof Date ? start.getTime() : start;
  const n = Math.ceil((hours * 3600) / stepS);
  for (let i = 0; i <= n; i++) {
    const t = t0 + i * stepS * 1000;
    const la = lookAngles(satrec, new Date(t), obs);
    if (!la) { prev = null; cur = null; continue; }
    const s = { t, ...la };
    if (la.el >= maskDeg) {
      if (!cur) {
        if (!prev) { prev = s; continue; }        // already up at window start: skip partial pass
        cur = { aos: interp(prev, s, maskDeg), azAos: s.az, track: [], maxEl: -90, tMax: t };
      }
      cur.track.push(s);
      if (la.el > cur.maxEl) { cur.maxEl = la.el; cur.tMax = t; }
    } else if (cur) {
      cur.los = interp(prev, s, maskDeg);
      cur.azLos = prev.az;
      let rr = 0;
      for (let k = 1; k < cur.track.length; k++) {
        const a = cur.track[k - 1], b = cur.track[k];
        rr = Math.max(rr, Math.abs((b.range - a.range) / ((b.t - a.t) / 1000)));
      }
      out.push({
        aos: cur.aos, los: cur.los, durationS: (cur.los - cur.aos) / 1000, maxEl: cur.maxEl, tMax: cur.tMax,
        azAos: cur.azAos, azLos: cur.azLos, maxRangeRateKmS: rr,
        track: cur.track.map((x) => ({ az: x.az, el: x.el })),
      });
      cur = null;
    }
    prev = s;
  }
  return out;
}

/** Peak Doppler shift (kHz) at `mhz` for a range rate in km/s. */
export const dopplerKHz = (mhz, rangeRateKmS) => (mhz * 1e3 * rangeRateKmS) / C_KM_S;

const POINTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
export const compass = (az) => POINTS[Math.round(((az % 360) / 22.5)) % 16];

// Receive antenna that works for each band with an RTL-SDR (500 kHz-1.766 GHz).
export function antennaFor(mhz) {
  if (mhz >= 136 && mhz <= 138) return 'V-dipole (2 × 53 cm, 120°) or QFH';
  if (mhz >= 144 && mhz <= 146) return 'V-dipole (2 × 51 cm) or 2 m Yagi';
  if (mhz >= 430 && mhz <= 440) return '70 cm Yagi or dual-band handheld Yagi';
  return 'Band-appropriate antenna';
}
