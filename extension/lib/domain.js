/**
 * Hostname extraction and normalization.
 * Never keeps path, query, fragment, or tab title.
 */

export function normalizeDomain(hostname) {
  if (!hostname || typeof hostname !== 'string') return '';
  let h = hostname.trim().toLowerCase().replace(/\.+$/, '');
  if (h.startsWith('www.')) {
    h = h.slice(4);
  }
  return h;
}

export function extractHostname(url, isIncognito = false) {
  if (isIncognito) return null;
  if (!url || typeof url !== 'string') return null;

  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return null;
  }

  const normalized = normalizeDomain(parsed.hostname);
  return normalized || null;
}
