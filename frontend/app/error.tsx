'use client';

import { useEffect } from 'react';
import * as Sentry from '@sentry/nextjs';
import { logEvent } from '@/lib/logger';

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    logEvent('error', 'ui_error_boundary', {
      error_type: error.name || 'Error',
      request_id: error.digest,
    });
    if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
      Sentry.captureException(error);
    }
  }, [error]);

  return (
    <div className="layout">
      <main className="main">
        <div className="alert" role="alert">
          <h2>Something went wrong</h2>
          <p>
            The interface encountered an unexpected error. Please try again.
            {error.digest ? ` Reference ID: ${error.digest}` : ''}
          </p>
          <button type="button" className="tab active" onClick={reset}>
            Try again
          </button>
        </div>
      </main>
    </div>
  );
}
