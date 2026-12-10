// Stand-in for next/dynamic outside Next.js: React.lazy + Suspense.
import React from 'react';

export default function dynamic(loader, opts = {}) {
  const Lazy = React.lazy(loader);
  return function Dynamic(props) {
    return (
      <React.Suspense fallback={opts.loading ? opts.loading() : null}>
        <Lazy {...props} />
      </React.Suspense>
    );
  };
}
