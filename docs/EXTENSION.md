# Browser Extension Installation & Maintenance (`OpenClaw Activity Companion`)

This extension reports **hostnames and non-incognito tab counts only** to the local collector on `127.0.0.1`. It never reads or sends full URLs, paths, queries, page titles, or incognito tabs.

> **Permission notice:** Installing the extension requests the `tabs` permission, which Chromium displays as *"Read your browsing history"*. The consent notice explains that only hostnames and tab counts are read, never paths, queries, or titles.

## Manual Install Procedure

1. Extract `dist/activity-extension-<version>.zip` to a **permanent folder** (for example `C:\Users\<you>\AppData\Local\OpenClaw\extension`).
   - Do **not** delete or move this folder after loading: Chromium loads unpacked extensions directly from disk.
2. Open the extensions page in your browser:
   - Chrome: `chrome://extensions`
   - Edge: `edge://extensions`
   - Brave: `brave://extensions`
3. Turn on **Developer mode** (top-right toggle).
4. Click **Load unpacked** and select the extracted folder (the one containing `manifest.json`).
5. Pin the **OpenClaw Activity** icon to the toolbar.
6. Open the popup, paste the **pairing code** from the desktop app, and click **Pair**.

## Updating the Extension

1. Replace the contents of the permanent extension folder with the files from the new zip.
2. Open `chrome://extensions` (or `edge://extensions` / `brave://extensions`) and click **Reload** on the extension card.
3. Open the popup to confirm the new version number.

## Windows Notes

- **Developer mode prompt:** Regular Windows Chrome may show a *"Disable developer mode extensions"* prompt on startup. Dismiss/cancel it and do **not** accept disabling.
- **No `.crx` or Web Store:** Regular Windows Chrome blocks `.crx` files from outside the Chrome Web Store, so this extension is distributed as a zip for **Load unpacked**.
- **Extension ID pinning:** Unpacked extension IDs depend on the folder path unless a `key` is set in `manifest.json`. Extension IDs are not pinned by default; pinning `allowed_extension_ids` in the collector bridge is optional.
- **Force-install by policy:** Group Policy / MDM force-install only works on managed (domain-joined) machines and is not part of this phase.

## Cross-Browser Manual Checklist

- [ ] **Google Chrome:** Loaded unpacked, paired, Work/Private/Reset buttons work, incognito tabs ignored.
- [ ] **Microsoft Edge:** Loaded unpacked, paired, Work/Private/Reset buttons work, incognito tabs ignored.
- [ ] **Brave:** Loaded unpacked, paired, Work/Private/Reset buttons work, incognito tabs ignored.


## Bridge Gate, Error Codes & Development Policy (CR-01)

The collector browser bridge listens on `127.0.0.1:<browser_bridge_port>` (default `18765`, configurable via `COLLECTOR_BROWSER_BRIDGE_PORT`).

### Gate Order
1. `Host` must be `127.0.0.1:<port>`, otherwise `403 forbidden_host`.
2. `Authorization: Bearer <pairing_secret>` is required (constant-time comparison), otherwise `401 unauthorized`.
3. If `Origin` is present, it must start with `chrome-extension://` (and match `allowed_extension_ids` if configured), otherwise `403 forbidden_origin` or `403 extension_not_allowed`.
4. If `Origin` is absent (e.g. MV3 service worker `GET /browser/policy`), the request is allowed because the valid bearer secret is present.
5. Rate limit (`429 rate_limited`) and org policy `browser_tracking_enabled` (`403 tracking_disabled`).

### Error Codes
| HTTP | `error` code | Meaning & Action |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or wrong pairing secret. Re-pair the extension with the code from the desktop Privacy screen. |
| 403 | `forbidden_origin` | Non-extension `Origin` header. Only the extension may call the bridge. |
| 403 | `extension_not_allowed` | Extension ID is not in `allowed_extension_ids`. |
| 403 | `forbidden_host` | `Host` header is not `127.0.0.1:<port>`. |
| 403 | `tracking_disabled` | Org policy has `browser_tracking_enabled: false`. Enable it on the server. |
| 429 | `rate_limited` | Too many requests; wait and retry. |
| 400 | `payload_invalid` | Malformed JSON or invalid fields. |

### Switching Browser Tracking On (Development)
1. `GET /v1/admin/policy` with your admin bearer token to fetch the current policy.
2. `PUT /v1/admin/policy` with the same policy object, changing only `"browser_tracking_enabled": true`.

### EOD Report Integration
Once `browser_activity` events are spooled, uploaded, and processed into `day_facts`, the backend EOD report (`backend/app/reporting/renderer.py`) automatically includes them in `## Activity Summary` (`Chrome peak` and `Longest Chrome session`) alongside system app-focus logs.
