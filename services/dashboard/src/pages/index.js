import Head from 'next/head';
import Link from 'next/link';
import { useAuth } from '../context/AuthContext';

// Platform root. NebulaX // OrbitGuard is one system with two surfaces over
// the same live event bus:
//   1. The Range: the cyber-physical wargame (red vs blue, space ops, director),
//      behind the role/login gate.
//   2. The OSINT console: an open space + cyber situational-awareness tool fed
//      by real public intelligence, usable on its own.

function Surface({ href, eyebrow, title, body, points, accent, cta }) {
  return (
    <Link href={href}
      className="group relative flex flex-col bg-og-panel border border-og-line hover:border-og-line2 rounded-sm p-6 sm:p-8 transition-colors">
      <span className={`absolute left-0 top-0 h-full w-[3px] ${accent.bar}`} aria-hidden />
      <div className={`og-label ${accent.text}`}>{eyebrow}</div>
      <h2 className="mt-2 text-3xl font-semibold tracking-tight text-og-text">{title}</h2>
      <p className="mt-3 text-[15px] leading-relaxed text-og-dim max-w-md">{body}</p>
      <ul className="mt-5 space-y-2 text-sm text-og-dim">
        {points.map((p) => (
          <li key={p} className="flex gap-2.5"><span className={`mt-2 w-1.5 h-1.5 rounded-full shrink-0 ${accent.bar}`} />{p}</li>
        ))}
      </ul>
      <span className={`mt-7 inline-flex items-center gap-2 text-sm font-medium ${accent.text}`}>
        {cta}<span className="transition-transform group-hover:translate-x-1" aria-hidden>→</span>
      </span>
    </Link>
  );
}

export default function PlatformHome() {
  const { user } = useAuth();
  return (
    <div className="og-root min-h-screen flex flex-col">
      <Head><title>NebulaX OrbitGuard</title></Head>
      <main className="flex-1 w-full max-w-5xl mx-auto px-4 sm:px-6 py-16 sm:py-24">
        <div className="flex items-center gap-3">
          <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden>
            <circle cx="16" cy="16" r="6" fill="#F0B341" />
            <ellipse cx="16" cy="16" rx="14" ry="5.5" fill="none" stroke="#6CC6EE" strokeWidth="1.6" transform="rotate(-28 16 16)" />
            <circle cx="27.2" cy="10.4" r="1.9" fill="#E6EBF2" />
          </svg>
          <span className="og-label text-og-mute">NebulaX // OrbitGuard</span>
        </div>
        <h1 className="mt-5 text-4xl sm:text-5xl font-semibold tracking-tight text-og-text max-w-3xl leading-[1.1]">
          Space and cyber operations, from the satellite to the ground segment.
        </h1>
        <p className="mt-5 text-lg text-og-dim max-w-2xl leading-relaxed">
          A live wargame against real NASA flight software, and an intelligence console built on real public
          feeds. Both run on the same event bus.
        </p>
        {user && (
          <p className="mt-4 text-sm text-og-low">Signed in as {user.username} ({user.role})</p>
        )}

        <div className="mt-12 grid grid-cols-1 md:grid-cols-2 gap-4">
          <Surface
            href="/range" eyebrow="Surface 01 · Wargame" title="The Range" cta="Enter the Range"
            accent={{ bar: 'bg-og-sky', text: 'text-og-sky' }}
            body="An adaptive adversary works through a kill chain against Astra Dynamics' ground network and the satellite's command link. Defenders only see evidence."
            points={[
              'Red, Blue, Space Ops and Director consoles',
              'Astra-1 on real NASA cFS, commanded over CCSDS',
              'Scored detection, containment and after-action report',
            ]}
          />
          <Surface
            href="/osint" eyebrow="Surface 02 · Intelligence" title="OSINT console" cta="Open the console"
            accent={{ bar: 'bg-og-amber', text: 'text-og-amber' }}
            body="Situational awareness for space and cyber from public sources: what's in orbit, what's being exploited, and what touches software you run."
            points={[
              'Live globe with SGP4-propagated CelesTrak catalog',
              'CVEs ranked by CISA KEV and FIRST EPSS, matched to your stack',
              'Close approaches, launches, space weather, threat indicators',
            ]}
          />
        </div>
      </main>
      <footer className="w-full max-w-5xl mx-auto px-4 sm:px-6 py-6 text-xs text-og-mute border-t border-og-line">
        Read-only intelligence: nothing here contacts the indicators it tracks. The Range is a closed lab.
      </footer>
    </div>
  );
}
