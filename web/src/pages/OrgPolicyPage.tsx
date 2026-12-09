import { useCallback, useEffect, useState } from "react";
import { fetchOrgPolicy, updateOrgPolicy } from "../api/client";
import type { OrgPolicyPayload, OrgPolicyResponse } from "../api/types";
import { ErrorState, LoadingState } from "../components/States";

function splitLines(raw: string): string[] {
  return raw
    .split(/\r?\n|,/)
    .map((s) => s.trim())
    .filter(Boolean);
}

const TIME_RE = /^\d{2}:\d{2}$/;

export function OrgPolicyPage() {
  const [policyRes, setPolicyRes] = useState<OrgPolicyResponse | null>(null);
  const [workDomains, setWorkDomains] = useState("");
  const [deniedDomains, setDeniedDomains] = useState("");
  const [deniedApps, setDeniedApps] = useState("");
  const [browserTracking, setBrowserTracking] = useState(false);
  const [days, setDays] = useState("mon,tue,wed,thu,fri");
  const [start, setStart] = useState("09:00");
  const [end, setEnd] = useState("18:00");
  const [timezone, setTimezone] = useState("Asia/Dhaka");
  const [noticeVersion, setNoticeVersion] = useState("1.0");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  const applyPolicy = (res: OrgPolicyResponse) => {
    setPolicyRes(res);
    setWorkDomains(res.policy.work_domains.join("\n"));
    setDeniedDomains(res.policy.denied_domains.join("\n"));
    setDeniedApps(res.policy.denied_apps.join("\n"));
    setBrowserTracking(res.policy.browser_tracking_enabled);
    setDays(res.policy.working_hours.days.join(","));
    setStart(res.policy.working_hours.start);
    setEnd(res.policy.working_hours.end);
    setTimezone(res.policy.working_hours.timezone);
    setNoticeVersion(res.policy.notice_version);
  };

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchOrgPolicy();
      applyPolicy(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load org policy");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const validate = (): OrgPolicyPayload | null => {
    setValidationError(null);
    if (!TIME_RE.test(start) || !TIME_RE.test(end)) {
      setValidationError("Working hours start and end must use HH:MM format.");
      return null;
    }
    if (start >= end) {
      setValidationError("Working hours start must be earlier than end.");
      return null;
    }
    const parsedDays = splitLines(days);
    if (parsedDays.length === 0) {
      setValidationError("At least one working day is required.");
      return null;
    }
    if (!timezone.trim() || !noticeVersion.trim()) {
      setValidationError("Timezone and notice version are required.");
      return null;
    }
    return {
      work_domains: splitLines(workDomains),
      denied_domains: splitLines(deniedDomains),
      denied_apps: splitLines(deniedApps),
      browser_tracking_enabled: browserTracking,
      working_hours: {
        days: parsedDays,
        start,
        end,
        timezone: timezone.trim(),
      },
      notice_version: noticeVersion.trim(),
    };
  };

  const handleRequestSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMessage(null);
    if (validate()) {
      setConfirmOpen(true);
    }
  };

  const handleConfirmSave = async () => {
    const payload = validate();
    if (!payload) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await updateOrgPolicy(payload);
      applyPolicy(updated);
      setConfirmOpen(false);
      setSavedMessage(`Saved policy version ${updated.version}.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save org policy");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState label="Loading org policy..." />;
  if (error && !policyRes) return <ErrorState message={error} />;

  return (
    <div className="page-container">
      <h1>Org Policy</h1>
      {policyRes && (
        <p className="muted">
          Current version: <strong>v{policyRes.version}</strong> | Last updated:{" "}
          {new Date(policyRes.updated_at).toLocaleString()}
        </p>
      )}
      {error && <ErrorState message={error} />}
      {validationError && <ErrorState message={validationError} />}
      {savedMessage && <p className="success-banner">{savedMessage}</p>}

      <form onSubmit={handleRequestSave} className="form-grid">
        <section className="card">
          <h2>Domains &amp; Apps</h2>
          <label>
            Work domains (one per line)
            <textarea
              rows={3}
              value={workDomains}
              onChange={(e) => setWorkDomains(e.target.value)}
            />
          </label>
          <div className="form-row-2">
            <label>
              Denied domains (one per line)
              <textarea
                rows={3}
                value={deniedDomains}
                onChange={(e) => setDeniedDomains(e.target.value)}
              />
            </label>
            <label>
              Denied apps (one per line)
              <textarea
                rows={3}
                value={deniedApps}
                onChange={(e) => setDeniedApps(e.target.value)}
              />
            </label>
          </div>
        </section>

        <section className="card">
          <h2>Browser Tracking</h2>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={browserTracking}
              onChange={(e) => setBrowserTracking(e.target.checked)}
            />
            Enable browser tracking
          </label>
        </section>

        <section className="card">
          <h2>Working Hours &amp; Notice</h2>
          <label>
            Working days (comma-separated)
            <input
              type="text"
              value={days}
              onChange={(e) => setDays(e.target.value)}
            />
          </label>
          <div className="form-row-2">
            <label>
              Start time (HH:MM)
              <input
                type="text"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label>
              End time (HH:MM)
              <input
                type="text"
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />
            </label>
          </div>
          <div className="form-row-2">
            <label>
              Timezone
              <input
                type="text"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
              />
            </label>
            <label>
              Notice version
              <input
                type="text"
                value={noticeVersion}
                onChange={(e) => setNoticeVersion(e.target.value)}
              />
            </label>
          </div>
        </section>

        <div className="button-row">
          <button type="submit" className="btn-primary" disabled={saving}>
            Save Policy
          </button>
        </div>
      </form>

      {confirmOpen && (
        <div className="card confirm-box" role="dialog" aria-label="Confirm policy update">
          <p>Are you sure you want to publish a new org policy version?</p>
          <div className="button-row">
            <button
              type="button"
              className="btn-primary"
              onClick={() => void handleConfirmSave()}
              disabled={saving}
            >
              {saving ? "Saving..." : "Confirm Save"}
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setConfirmOpen(false)}
              disabled={saving}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
