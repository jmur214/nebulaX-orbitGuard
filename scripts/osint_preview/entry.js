// Static preview entry: the real OSINT console, fed from an embedded snapshot.
import React from 'react';
import { createRoot } from 'react-dom/client';
import OsintApp from '../../services/dashboard/src/components/osint/OsintApp';
import { staticSource } from '../../services/dashboard/src/components/osint/source';

const source = staticSource(window.__OG_SNAPSHOT__);
createRoot(document.getElementById('og-app')).render(<OsintApp source={source} />);
