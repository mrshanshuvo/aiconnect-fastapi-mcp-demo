import * as Sentry from '@sentry/nextjs';
import {
  getFrontendEnvironment,
  getFrontendRelease,
  scrubFrontendSentryEvent,
} from '@/lib/monitoring';

export async function register() {
  const dsn = process.env.SENTRY_DSN || process.env.NEXT_PUBLIC_SENTRY_DSN;
  if (!dsn) {
    return;
  }

  Sentry.init({
    dsn,
    environment: getFrontendEnvironment(),
    release: getFrontendRelease(),
    tracesSampleRate: 0,
    // PII, cookies, query strings, request bodies, and sensitive headers are stripped in beforeSend.
    beforeSend: scrubFrontendSentryEvent,
    initialScope: {
      tags: { service: 'devstack-advisor-web', runtime: process.env.NEXT_RUNTIME || 'nodejs' },
    },
  });
}

export const onRequestError = Sentry.captureRequestError;
