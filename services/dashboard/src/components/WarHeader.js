import React, { useState, useEffect } from 'react';
import axios from 'axios';

// Shared header. The DEFCON here is the single fused threat condition from the
// director scoreboard (/scores) — the one accurate, system-wide level. The bar
// shows blue's detection coverage of red's activity.
export default function WarHeader({ title, subtitle }) {
    const [director, setDirector] = useState({ defcon: 5, status: "LOADING", detection_coverage_pct: 0 });

    useEffect(() => {
        const fetchScores = async () => {
            try {
                const res = await axios.get(`/api/proxy/scores`);
                setDirector(res.data.director);
            } catch (e) {
                console.error("Scores error:", e);
            }
        };
        fetchScores();
        const id = setInterval(fetchScores, 5000);
        return () => clearInterval(id);
    }, []);

    const defconColor = {
        1: 'text-red-600 animate-pulse', 2: 'text-red-500',
        3: 'text-amber-500', 4: 'text-green-500', 5: 'text-blue-500',
    }[director.defcon] || 'text-blue-500';
    const coverage = Math.round(director.detection_coverage_pct || 0);

    return (
        <header className="mb-8 border-b border-slate-800 pb-4">
            <div className="flex justify-between items-end mb-4">
                <div>
                    <h1 className="text-4xl font-black tracking-tighter text-white mb-1">
                        ASTRA <span className="text-cyan-500">DYNAMICS</span>
                    </h1>
                    <p className="text-xs text-slate-500 tracking-[0.3em] uppercase">
                        {title} // {subtitle}
                    </p>
                </div>
                <div className="text-right">
                    <div className={`text-2xl font-black tracking-widest ${defconColor}`}>
                        DEFCON {director.defcon}
                    </div>
                    <div className="text-[10px] text-slate-600 uppercase">
                        Fused Threat Level · {director.status}
                    </div>
                </div>
            </div>

            {/* Blue detection coverage of red's activity */}
            <div className="w-full">
                <div className="flex justify-between text-[10px] text-slate-500 uppercase mb-1">
                    <span>Blue detection coverage</span>
                    <span className="text-slate-300 font-bold">{coverage}%</span>
                </div>
                <div className="w-full h-3 bg-slate-900 rounded-full overflow-hidden border border-slate-700">
                    <div
                        className={`h-full transition-all duration-1000 ${coverage >= 80 ? 'bg-emerald-600' : coverage >= 40 ? 'bg-amber-500' : 'bg-red-600'}`}
                        style={{ width: `${coverage}%` }}
                    />
                </div>
            </div>
        </header>
    );
}
