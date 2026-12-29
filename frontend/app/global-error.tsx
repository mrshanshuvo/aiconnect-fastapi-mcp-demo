'use client';

import { useEffect } from 'react';
import * as Sentry from '@sentry/nextjs';
import { logEvent } from '@/lib/logger';

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    logEvent('error', 'global_error_boundary', {
      error_type: error.name || 'Error',
      request_id: error.digest,
    });
    if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
      Sentry.captureException(error);
    }
  }, [error]);

  return (
    <html lang="en">
      <body>
        <main style={{ padding: '2rem', fontFamily: 'system-ui, sans-serif' }}>
          <h2>Application error</h2>
          <p>
            An unexpected error occurred while rendering DevStack Advisor.
            {error.digest ? ` Reference ID: ${error.digest}` : ''}
          </p>
          <button type="button" onClick={reset}>
            Reload view
          </button>
        </main>
      </body>
    </html>
  );
}
