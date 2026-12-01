import { normalizeDomain } from './domain.js';

function matchesList(domain, list) {
  if (!Array.isArray(list) || !domain) return false;
  for (const entry of list) {
    const norm = normalizeDomain(entry);
    if (!norm) continue;
    if (domain === norm || domain.endsWith('.' + norm)) {
      return true;
    }
  }
  return false;
}

/**
 * Classify a normalized domain as 'private', 'work', or 'other'.
 * Denied / private domains always take precedence over work domains.
 */
export function classifyDomain(domain, policy = {}) {
  const norm = normalizeDomain(domain);
  if (!norm) return 'private';

  if (matchesList(norm, policy.denied_domains) || matchesList(norm, policy.private_domains)) {
    return 'private';
  }
  if (matchesList(norm, policy.work_domains)) {
    return 'work';
  }
  return 'other';
}
