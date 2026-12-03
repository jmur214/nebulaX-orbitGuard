import React, { useState, useEffect } from 'react';
import axios from 'axios';

// Cross-domain timeline + after-action report for the Director view.
const ACTOR_COLOR = {
    red: 'text-red-400 border-red-900/50',
    blue: 'text-blue-400 border-blue-900/50',
    space: 'text-emerald-400 border-emerald-900/50',
    target: 'text-amber-400 border-amber-900/40',
    system: 'text-slate-400 border-slate-800',
};

function timeOf(iso) {
    try { return new Date(iso).toLocaleTimeString(); } catch { return ''; }
}

export default function DirectorTimeline() {
    const [timeline, setTimeline] = useState([]);
    const [aar, setAar] = useState(null);

    useEffect(() => {
        const fetch = async () => {
            try {
                const [t, a] = await Promise.all([
                    axios.get('/api/proxy/director/timeline?limit=40'),
                    axios.get('/api/proxy/director/afteraction'),
                ]);
                setTimeline(t.data.timeline || []);
                setAar(a.data);
            } catch (e) { console.error('Director view error:', e); }
        };
        fetch();
        const id = setInterval(fetch, 5000);
        return () => clearInterval(id);
    }, []);

    return (
        <div className="space-y-4">
            {aar && (
                <div className="bg-cyan-950/20 border border-cyan-900/50 p-4 rounded-sm">
                    <h3 className="text-xs font-bold text-cyan-400 tracking-widest mb-2">AFTER-ACTION</h3>
                    <p className="text-sm text-white mb-2">{aar.verdict}</p>
                    <ul className="list-disc list-inside text-[11px] text-slate-400 space-y-0.5">
                        {aar.recommendations?.map((r, i) => <li key={i}>{r}</li>)}
                    </ul>
                </div>
            )}
            <div className="bg-slate-950/40 border border-slate-800 p-4 rounded-sm">
                <h3 className="text-xs font-bold text-slate-400 tracking-widest mb-3">CROSS-DOMAIN TIMELINE</h3>
                <div className="space-y-1 max-h-[420px] overflow-y-auto font-mono text-[11px]">
                    {timeline.length === 0 && <div className="text-slate-600">no activity yet…</div>}
                    {timeline.map((e, i) => (
                        <div key={i} className={`flex gap-2 items-baseline border-l-2 pl-2 ${ACTOR_COLOR[e.actor] || ACTOR_COLOR.system}`}>
                            <span className="text-slate-600 shrink-0">{timeOf(e.ts)}</span>
                            <span className="uppercase shrink-0 w-12">{e.actor}</span>
                            <span className="text-slate-300">
                                {e.label}{e.technique ? ` · ${e.technique}` : ''}{e.asset ? ` · ${e.asset}` : ''}
                                {e.ground_truth && <span className="ml-1 text-red-500/70">[ground truth]</span>}
                            </span>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
}
