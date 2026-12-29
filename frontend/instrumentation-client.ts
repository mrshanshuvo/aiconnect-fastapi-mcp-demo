import * as Sentry from '@sentry/nextjs';
import {
  getFrontendEnvironment,
  getFrontendRelease,
  scrubFrontendSentryEvent,
} from '@/lib/monitoring';

const dsn = process.env.NEXT_PUBLIC_SENTRY_DSN;

if (dsn) {
  Sentry.init({
    dsn,
    environment: getFrontendEnvironment(),
    release: getFrontendRelease(),
    tracesSampleRate: 0,
    // PII, cookies, query strings, request bodies, and sensitive headers are stripped in beforeSend.
    beforeSend: scrubFrontendSentryEvent,
    initialScope: {
      tags: { service: 'devstack-advisor-web', runtime: 'browser' },
    },
  });
}
