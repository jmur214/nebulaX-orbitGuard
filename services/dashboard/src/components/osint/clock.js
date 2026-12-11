// Simulation clock shared by the globe, the time bar and encounter playback.
// Live = real time at 1x; otherwise a scrubbed / sped-up / paused time.
import { useEffect, useState } from 'react';

export function createClock() {
  let simBase = Date.now();
  let realBase = Date.now();
  let rate = 1;
  let paused = false;
  const subs = new Set();
  const emit = () => subs.forEach((f) => f());
  const now = () => (paused ? simBase : simBase + (Date.now() - realBase) * rate);
  const rebase = () => { simBase = now(); realBase = Date.now(); };
  return {
    now,
    get rate() { return rate; },
    get paused() { return paused; },
    get live() { return !paused && rate === 1 && Math.abs(now() - Date.now()) < 3000; },
    set(t) { simBase = t; realBase = Date.now(); emit(); },
    setRate(r) { rebase(); rate = r; emit(); },
    pause() { if (!paused) { rebase(); paused = true; emit(); } },
    play() { if (paused) { realBase = Date.now(); paused = false; emit(); } },
    goLive() { simBase = Date.now(); realBase = Date.now(); rate = 1; paused = false; emit(); },
    subscribe(f) { subs.add(f); return () => subs.delete(f); },
  };
}

/** Re-render on clock changes and every `ms` while it runs. */
export function useClock(clock, ms = 250) {
  const [, tick] = useState(0);
  useEffect(() => {
    const un = clock.subscribe(() => tick((x) => x + 1));
    const t = setInterval(() => tick((x) => x + 1), ms);
    return () => { un(); clearInterval(t); };
  }, [clock, ms]);
  return clock.now();
}
