import Link from 'next/link';
import { useAuth } from '../context/AuthContext';

// Platform root. NebulaX // OrbitGuard is one system with two surfaces:
//   1. The RANGE  — the cyber-physical wargame (red vs blue, space, fusion),
//                   behind the role/login gate.
//   2. The OSINT TOOL — an open space + cyber situational-awareness console,
//                   fed by the same live intelligence, usable on its own.
// They share the event bus and data; this page lets you pick which you want.
export default function PlatformHome() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center font-mono p-4">

      <div className="text-center mb-12">
        <h1 className="text-6xl font-black text-white tracking-tighter mb-2">
          NEBULA<span className="text-cyan-500">X</span>
          <span className="text-slate-600"> // </span>
          <span className="text-amber-500">ORBIT</span>GUARD
        </h1>
        <p className="text-slate-500 tracking-[0.4em] text-sm uppercase">
          Space &times; Cyber Operations Platform
        </p>
        {user && (
          <div className="mt-4 text-emerald-500 text-xs tracking-widest border border-emerald-900/50 bg-emerald-950/20 inline-block px-4 py-1 rounded-full">
            IDENTITY VERIFIED: {user.username.toUpperCase()} // {user.role}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-4xl w-full">

        {/* THE RANGE — wargame */}
        <Link href="/range" className="cursor-pointer group relative overflow-hidden bg-cyan-950/20 border border-cyan-900/50 p-10 hover:bg-cyan-900/30 transition-all duration-300 hover:scale-[1.02]">
          <div className="absolute top-0 right-0 p-5 opacity-20 group-hover:opacity-50 transition-opacity">
            <svg className="w-20 h-20 text-cyan-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" strokeWidth="1.5"></circle><circle cx="12" cy="12" r="3.5" strokeWidth="1.5"></circle><path strokeLinecap="round" strokeWidth="1.5" d="M12 1.5v4M12 18.5v4M1.5 12h4M18.5 12h4"></path></svg>
          </div>
          <div className="text-[10px] text-cyan-600 tracking-[0.3em] mb-3">SURFACE 01</div>
          <h2 className="text-3xl font-black text-cyan-400 mb-3">THE RANGE</h2>
          <p className="text-cyan-200/50 text-sm leading-relaxed">
            The live cyber-physical wargame. Red breaches, Blue detects and contains,
            Space keeps the link, the Director sees it all. Real adversary kill-chains
            against real flight software.
          </p>
          <div className="mt-5 flex flex-wrap gap-2 text-[10px]">
            <span className="px-2 py-0.5 bg-red-950/40 border border-red-900/40 text-red-400">RED</span>
            <span className="px-2 py-0.5 bg-blue-950/40 border border-blue-900/40 text-blue-400">BLUE</span>
            <span className="px-2 py-0.5 bg-emerald-950/40 border border-emerald-900/40 text-emerald-400">SPACE</span>
            <span className="px-2 py-0.5 bg-purple-950/40 border border-purple-900/40 text-purple-400">FUSION</span>
          </div>
        </Link>

        {/* THE OSINT TOOL */}
        <Link href="/osint" className="cursor-pointer group relative overflow-hidden bg-amber-950/20 border border-amber-900/50 p-10 hover:bg-amber-900/30 transition-all duration-300 hover:scale-[1.02]">
          <div className="absolute top-0 right-0 p-5 opacity-20 group-hover:opacity-50 transition-opacity">
            <svg className="w-20 h-20 text-amber-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
          </div>
          <div className="text-[10px] text-amber-600 tracking-[0.3em] mb-3">SURFACE 02</div>
          <h2 className="text-3xl font-black text-amber-400 mb-3">OSINT TOOL</h2>
          <p className="text-amber-200/50 text-sm leading-relaxed">
            A standalone situational-awareness console for space and cyber. Track
            satellites, conjunctions, launches and space weather; triage CVEs by
            KEV/EPSS; look up indicators; watch what you care about. Open &mdash; no login.
          </p>
          <div className="mt-5 flex flex-wrap gap-2 text-[10px]">
            <span className="px-2 py-0.5 bg-amber-950/40 border border-amber-900/40 text-amber-400">SATELLITES</span>
            <span className="px-2 py-0.5 bg-amber-950/40 border border-amber-900/40 text-amber-400">CVE / KEV</span>
            <span className="px-2 py-0.5 bg-amber-950/40 border border-amber-900/40 text-amber-400">INDICATORS</span>
            <span className="px-2 py-0.5 bg-amber-950/40 border border-amber-900/40 text-amber-400">SPACE SA</span>
          </div>
        </Link>

      </div>

      <div className="mt-12 text-slate-600 text-xs tracking-widest">
        ONE PLATFORM &middot; TWO SURFACES &middot; SHARED LIVE INTELLIGENCE
      </div>
    </div>
  );
}
