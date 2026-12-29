export type LogLevel = 'info' | 'warn' | 'error';

export interface LogContext {
  request_id?: string;
  route?: string;
  status_code?: number;
  duration_ms?: number;
  error_type?: string;
  [key: string]: unknown;
}

const SERVICE_NAME = 'devstack-advisor-web';
const SAFE_REQUEST_ID_RE = /^[A-Za-z0-9._:-]{1,64}$/;
const SENSITIVE_KEY_PARTS = [
  'authorization',
  'cookie',
  'token',
  'api_key',
  'apikey',
  'secret',
  'password',
  'dsn',
  'prompt',
  'body',
];

export function sanitizeRequestId(raw: string | null | undefined): string | undefined {
  if (!raw) return undefined;
  const trimmed = raw.trim();
  return SAFE_REQUEST_ID_RE.test(trimmed) ? trimmed : undefined;
}

export function redactValue(value: string): string {
  return value
    .replace(/\bBearer\s+[A-Za-z0-9._~+/=-]+/gi, 'Bearer [REDACTED]')
    .replace(/https?:\/\/[A-Za-z0-9]+@[^\s/]*sentry\.io\/\S+/g, '[REDACTED_SENTRY_DSN]')
    .replace(/\b(tpk_|sk-|ghp_|gho_|sntrys_)[A-Za-z0-9_-]{8,}/g, '[REDACTED_TOKEN]');
}

function sanitizeContext(ctx?: LogContext): Record<string, unknown> {
  if (!ctx) return {};
  const cleaned: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(ctx)) {
    const lowered = key.toLowerCase();
    if (SENSITIVE_KEY_PARTS.some((part) => lowered.includes(part))) {
      cleaned[key] = '[REDACTED]';
    } else if (typeof value === 'string') {
      cleaned[key] = redactValue(value);
    } else if (typeof value === 'number' || typeof value === 'boolean' || value === null) {
      cleaned[key] = value;
    }
  }
  return cleaned;
}

export function logEvent(level: LogLevel, event: string, context?: LogContext): void {
  const entry = {
    timestamp: new Date().toISOString(),
    level: level.toUpperCase(),
    service: SERVICE_NAME,
    environment: process.env.NEXT_PUBLIC_APP_ENV || process.env.NODE_ENV || 'development',
    event: redactValue(event),
    ...sanitizeContext(context),
  };

  const sink = level === 'error' ? console.error : level === 'warn' ? console.warn : console.info;
  if (process.env.NODE_ENV === 'production') {
    sink(JSON.stringify(entry));
  } else {
    sink(`[${entry.service}] ${entry.level} ${entry.event}`, sanitizeContext(context));
  }
}
