import assert from 'node:assert/strict';
import test from 'node:test';
import { redactValue, sanitizeRequestId } from './logger.ts';

test('sanitizeRequestId accepts safe IDs and rejects unsafe strings', () => {
  assert.equal(sanitizeRequestId('req-123_abc.01'), 'req-123_abc.01');
  assert.equal(sanitizeRequestId('bad id with spaces'), undefined);
  assert.equal(sanitizeRequestId('x'.repeat(65)), undefined);
  assert.equal(sanitizeRequestId(null), undefined);
});

test('redactValue masks Bearer tokens, Sentry DSNs, and API keys', () => {
  assert.equal(
    redactValue('Authorization: Bearer eyJhbGciOi.secret'),
    'Authorization: Bearer [REDACTED]',
  );
  assert.equal(
    redactValue('dsn=https://abcd@o123.ingest.sentry.io/456'),
    'dsn=[REDACTED_SENTRY_DSN]',
  );
  assert.equal(redactValue('key=tpk_1234567890abcdef'), 'key=[REDACTED_TOKEN]');
});
