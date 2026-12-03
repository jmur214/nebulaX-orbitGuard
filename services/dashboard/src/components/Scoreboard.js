import React, { useState, useEffect } from 'react';
import axios from 'axios';

// Per-role scoreboard from /scores. `role` is one of red | blue | space | director.
// Each role is scored on its own terms (docs/VISION.md): red from ground truth,
// defenders from evidence.
const ROLE_META = {
    red: { label: 'RED — ADVERSARY', accent: 'text-red-400', border: 'border-red-900/50', bg: 'bg-red-950/20' },
    blue: { label: 'BLUE — SOC', accent: 'text-blue-400', border: 'border-blue-900/50', bg: 'bg-blue-950/20' },
    space: { label: 'SPACE OPS — ASTRA-1', accent: 'text-emerald-400', border: 'border-emerald-900/50', bg: 'bg-emerald-950/20' },
    director: { label: 'DIRECTOR — MISSION IMPACT', accent: 'text-cyan-400', border: 'border-cyan-900/50', bg: 'bg-cyan-950/20' },
};

function Stat({ label, value, highlight }) {
    return (
        <div className="flex justify-between items-baseline py-1">
            <span className="text-[11px] uppercase tracking-wider text-slate-500">{label}</span>
            <span className={`font-mono font-bold ${highlight ? 'text-white' : 'text-slate-300'}`}>{value}</span>
        </div>
    );
}

export default function Scoreboard({ role }) {
    const [scores, setScores] = useState(null);
    const meta = ROLE_META[role] || ROLE_META.director;

    useEffect(() => {
        const fetch = async () => {
            try {
                const res = await axios.get(`/api/proxy/scores`);
                setScores(res.data);
            } catch (e) {
                console.error('Scores error:', e);
            }
        };
        fetch();
        const id = setInterval(fetch, 5000);
        return () => clearInterval(id);
    }, []);

    const d = scores ? scores[role] : null;

    return (
        <div className={`${meta.bg} border ${meta.border} p-5 rounded-sm`}>
            <h2 className={`text-sm font-bold ${meta.accent} mb-3 border-b border-slate-800 pb-2 tracking-widest`}>
                {meta.label}
            </h2>
            {!d ? (
                <div className="text-slate-600 text-xs">loading…</div>
            ) : (
                <div className="space-y-0.5">
                    {role === 'red' && <>
                        <Stat label="Objectives completed" value={d.objectives_completed} highlight />
                        <Stat label="Actions taken" value={d.actions} />
                        <Stat label="Techniques (ATT&CK)" value={d.technique_count} />
                        <Stat label="Assets targeted" value={d.assets_targeted?.length ?? 0} />
                        {d.techniques_used?.length > 0 &&
                            <div className="pt-2 text-[10px] text-slate-600 font-mono break-words">{d.techniques_used.join('  ')}</div>}
                    </>}
                    {role === 'blue' && <>
                        <Stat label="Detection coverage" value={`${d.coverage_pct}%`} highlight />
                        <Stat label="Actions detected" value={`${d.actions_detected} / ${d.red_actions}`} />
                        <Stat label="Mean time to detect" value={d.mttd_seconds != null ? `${d.mttd_seconds}s` : '—'} />
                        <Stat label="Sources contained" value={d.ips_contained} highlight={d.ips_contained > 0} />
                        <Stat label="Mean time to contain" value={d.mttc_seconds != null ? `${d.mttc_seconds}s` : '—'} />
                        <Stat label="False positives" value={d.false_positives} />
                    </>}
                    {role === 'space' && <>
                        <Stat label="Downlink" value={d.link} highlight />
                        <Stat label="Command authenticity" value={`${d.command_authenticity_pct}%`} />
                        <Stat label="Unauthorized commands" value={d.unauthorized_commands} highlight={d.unauthorized_commands > 0} />
                        <Stat label="Authorized commands" value={d.authorized_commands} />
                        {d.orbit && <>
                            <Stat label="In contact" value={d.orbit.in_contact ? 'YES' : 'no'} />
                            {d.orbit.next_contact_in_s != null &&
                                <Stat label="Next pass" value={`${Math.round(d.orbit.next_contact_in_s / 60)} min`} />}
                        </>}
                    </>}
                    {role === 'director' && <>
                        <Stat label="DEFCON" value={d.defcon} highlight />
                        <Stat label="Status" value={d.status} />
                        <Stat label="Detection coverage" value={`${d.detection_coverage_pct}%`} />
                        <Stat label="Unauthorized sat commands" value={d.mission_impact?.unauthorized_spacecraft_commands} highlight={d.mission_impact?.unauthorized_spacecraft_commands > 0} />
                        <Stat label="Successful intrusions" value={d.mission_impact?.successful_intrusions} />
                        <Stat label="Undetected actions" value={d.mission_impact?.undetected_actions} />
                    </>}
                </div>
            )}
        </div>
    );
}
