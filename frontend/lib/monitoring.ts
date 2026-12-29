import type { ErrorEvent, EventHint } from '@sentry/nextjs';
import { redactValue } from '@/lib/logger';

const SENSITIVE_HEADER_PARTS = ['authorization', 'cookie', 'set-cookie', 'x-api-key', 'token'];

export function getFrontendEnvironment(): string {
  return process.env.NEXT_PUBLIC_APP_ENV || process.env.NEXT_PUBLIC_VERCEL_ENV || process.env.NODE_ENV || 'development';
}

export function getFrontendRelease(): string | undefined {
  const sha = process.env.NEXT_PUBLIC_VERCEL_GIT_COMMIT_SHA || process.env.VERCEL_GIT_COMMIT_SHA;
  return sha ? sha.slice(0, 12) : undefined;
}

export function scrubFrontendSentryEvent(event: ErrorEvent, _hint?: EventHint): ErrorEvent {
  if (event.user) {
    delete event.user;
  }

  if (event.request) {
    delete event.request.data;
    delete event.request.cookies;
    delete event.request.query_string;
    if (event.request.headers) {
      const cleaned: Record<string, string> = {};
      for (const [k, v] of Object.entries(event.request.headers)) {
        const isSensitive = SENSITIVE_HEADER_PARTS.some((p) => k.toLowerCase().includes(p));
        cleaned[k] = isSensitive ? '[REDACTED]' : redactValue(String(v));
      }
      event.request.headers = cleaned;
    }
  }

  if (event.exception?.values) {
    for (const exc of event.exception.values) {
      if (exc.value) {
        exc.value = redactValue(exc.value);
      }
    }
  }

  return event;
}
