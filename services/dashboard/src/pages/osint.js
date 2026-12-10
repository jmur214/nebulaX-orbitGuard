import Head from 'next/head';
import dynamic from 'next/dynamic';
import { useMemo } from 'react';
import { apiSource } from '../components/osint/source';

// The OSINT console is fully client-side (canvas globe, in-browser SGP4), so it
// is loaded without SSR. Data comes from the core API through the /api/proxy
// rewrite; the same component also powers the static preview build.
const OsintApp = dynamic(() => import('../components/osint/OsintApp'), {
  ssr: false,
  loading: () => <div style={{ background: '#090D14', minHeight: '100vh' }} />,
});

export default function OsintPage() {
  const source = useMemo(() => apiSource('/api/proxy'), []);
  return (
    <>
      <Head><title>OrbitGuard OSINT</title></Head>
      <OsintApp source={source} platformHref="/" />
    </>
  );
}
