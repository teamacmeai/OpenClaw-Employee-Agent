/**
 * Map a bridge HTTP response or network error to a user-facing popup status.
 * @param {number|null} status
 * @param {string|null} errorCode
 * @param {boolean} networkError
 * @returns {{ message: string, code: string, blocked: boolean }}
 */
export function mapConnectionError(status, errorCode, networkError = false) {
  if (networkError) {
    return { message: 'Collector not reachable', code: 'network_error', blocked: true };
  }
  if (status === 200) {
    return { message: 'Connected', code: 'ok', blocked: false };
  }
  if (status === 401 || errorCode === 'unauthorized') {
    return { message: 'Not paired', code: errorCode || 'unauthorized', blocked: true };
  }
  if (errorCode === 'tracking_disabled') {
    return {
      message: 'Browser tracking is switched off by your organization',
      code: 'tracking_disabled',
      blocked: true,
    };
  }
  if (
    errorCode === 'forbidden_origin' ||
    errorCode === 'extension_not_allowed' ||
    errorCode === 'forbidden_host'
  ) {
    return { message: 'Blocked by the collector', code: errorCode, blocked: true };
  }
  if (status === 429 || errorCode === 'rate_limited') {
    return { message: 'Too many requests', code: errorCode || 'rate_limited', blocked: true };
  }
  return {
    message: 'Blocked by the collector',
    code: errorCode || `http_${status ?? 'unknown'}`,
    blocked: true,
  };
}
