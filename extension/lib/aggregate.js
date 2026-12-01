/**
 * Pure aggregation helpers for active-tab time and non-incognito tab counts.
 */

const MAX_TICK_SECONDS = 120;

export function createAccumulator(nowMs = null) {
  return {
    domains: {},
    otherSeconds: 0,
    openTabs: 0,
    lastTickMs: nowMs,
  };
}

export function recordTick(acc, { nowMs, isIdle, isFocused, domain, classification, openTabs }) {
  const next = {
    domains: { ...(acc?.domains || {}) },
    otherSeconds: acc?.otherSeconds || 0,
    openTabs: typeof openTabs === 'number' && openTabs >= 0 ? openTabs : (acc?.openTabs || 0),
    lastTickMs: nowMs,
  };

  if (acc?.lastTickMs != null && nowMs > acc.lastTickMs && !isIdle && isFocused && domain) {
    const elapsedSec = Math.min(Math.floor((nowMs - acc.lastTickMs) / 1000), MAX_TICK_SECONDS);
    if (elapsedSec > 0 && classification !== 'private') {
      if (classification === 'work') {
        next.domains[domain] = (next.domains[domain] || 0) + elapsedSec;
      } else {
        next.otherSeconds += elapsedSec;
      }
    }
  }

  return next;
}

export function drainAccumulator(acc, nowMs = Date.now()) {
  const payload = {
    domains: { ...(acc?.domains || {}) },
    other_seconds: acc?.otherSeconds || 0,
    open_tabs: acc?.openTabs || 0,
  };
  return {
    payload,
    nextAcc: createAccumulator(nowMs),
  };
}
