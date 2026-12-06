import test from 'node:test';
import assert from 'node:assert/strict';

import { extractHostname, normalizeDomain } from '../lib/domain.js';
import { classifyDomain } from '../lib/policy.js';
import { createAccumulator, recordTick, drainAccumulator } from '../lib/aggregate.js';

test('domain extraction normalizes www and strips path/query/incognito', () => {
  assert.equal(normalizeDomain('WWW.GitHub.COM.'), 'github.com');
  assert.equal(extractHostname('https://www.github.com/org/repo?tab=1#top'), 'github.com');
  assert.equal(extractHostname('http://docs.python.org/3/library/'), 'docs.python.org');
  assert.equal(extractHostname('chrome://extensions'), null);
  assert.equal(extractHostname('file:///C:/secret.txt'), null);
  assert.equal(extractHostname('https://github.com/org/repo', true), null);
});

test('policy classification respects denied/private precedence over work', () => {
  const policy = {
    work_domains: ['github.com', 'google.com'],
    private_domains: ['mail.google.com'],
    denied_domains: ['bank.example.com'],
  };
  assert.equal(classifyDomain('github.com', policy), 'work');
  assert.equal(classifyDomain('docs.google.com', policy), 'work');
  assert.equal(classifyDomain('mail.google.com', policy), 'private');
  assert.equal(classifyDomain('login.bank.example.com', policy), 'private');
  assert.equal(classifyDomain('news.ycombinator.com', policy), 'other');
});

test('accumulator counts active focused non-idle time and drains cleanly', () => {
  let acc = createAccumulator(1000);
  acc = recordTick(acc, {
    nowMs: 16000,
    isIdle: false,
    isFocused: true,
    domain: 'github.com',
    classification: 'work',
    openTabs: 5,
  });
  acc = recordTick(acc, {
    nowMs: 31000,
    isIdle: false,
    isFocused: true,
    domain: 'news.ycombinator.com',
    classification: 'other',
    openTabs: 6,
  });
  // Idle tick should not add time
  acc = recordTick(acc, {
    nowMs: 46000,
    isIdle: true,
    isFocused: true,
    domain: 'github.com',
    classification: 'work',
    openTabs: 6,
  });
  // Private tick should not add time
  acc = recordTick(acc, {
    nowMs: 61000,
    isIdle: false,
    isFocused: true,
    domain: 'mail.google.com',
    classification: 'private',
    openTabs: 6,
  });

  const { payload, nextAcc } = drainAccumulator(acc, 61000);
  assert.deepEqual(payload, {
    domains: { 'github.com': 15 },
    other_seconds: 15,
    open_tabs: 6,
  });
  assert.deepEqual(nextAcc.domains, {});
  assert.equal(nextAcc.otherSeconds, 0);
});

import { mapConnectionError } from '../lib/connection.js';

test('mapConnectionError maps all bridge status and error codes', () => {
  assert.deepEqual(mapConnectionError(200, null, false), {
    message: 'Connected',
    code: 'ok',
    blocked: false,
  });
  assert.deepEqual(mapConnectionError(401, 'unauthorized', false), {
    message: 'Not paired',
    code: 'unauthorized',
    blocked: true,
  });
  assert.deepEqual(mapConnectionError(403, 'tracking_disabled', false), {
    message: 'Browser tracking is switched off by your organization',
    code: 'tracking_disabled',
    blocked: true,
  });
  assert.deepEqual(mapConnectionError(403, 'forbidden_origin', false), {
    message: 'Blocked by the collector',
    code: 'forbidden_origin',
    blocked: true,
  });
  assert.deepEqual(mapConnectionError(403, 'extension_not_allowed', false), {
    message: 'Blocked by the collector',
    code: 'extension_not_allowed',
    blocked: true,
  });
  assert.deepEqual(mapConnectionError(429, 'rate_limited', false), {
    message: 'Too many requests',
    code: 'rate_limited',
    blocked: true,
  });
  assert.deepEqual(mapConnectionError(null, null, true), {
    message: 'Collector not reachable',
    code: 'network_error',
    blocked: true,
  });
});
