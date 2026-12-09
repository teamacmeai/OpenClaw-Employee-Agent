import { useCallback, useEffect, useState } from "react";
import {
  fetchMyComputers,
  fetchMyConsents,
  revokeMyComputer,
  withdrawMyConsent,
} from "../api/client";
import type { ComputerSummary, ConsentItem } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

export function MyAccountPage() {
  const [computers, setComputers] = useState<ComputerSummary[]>([]);
  const [consents, setConsents] = useState<ConsentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [compData, consentData] = await Promise.all([
        fetchMyComputers(),
        fetchMyConsents(),
      ]);
      setComputers(compData);
      setConsents(consentData);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load account");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRevoke = async (id: string) => {
    setActionError(null);
    try {
      const updated = await revokeMyComputer(id);
      setComputers((prev) => prev.map((c) => (c.id === id ? updated : c)));
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to revoke computer");
    }
  };

  const handleWithdraw = async (
    scope: "activity_capture" | "learning" | "documents" | "exit_interview",
  ) => {
    setActionError(null);
    try {
      const updated = await withdrawMyConsent(scope);
      setConsents((prev) =>
        prev.map((c) => (c.id === updated.id ? updated : c)),
      );
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to withdraw consent");
    }
  };

  if (loading) return <LoadingState label="Loading account..." />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="page-container">
      <h1>My Account</h1>
      {actionError && <ErrorState message={actionError} />}

      <section className="card">
        <h2>My Computers</h2>
        {computers.length === 0 ? (
          <EmptyState
            title="No computers enrolled"
            description="Enroll a computer using the desktop app and an enrollment code."
          />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Hostname</th>
                <th>OS</th>
                <th>Collector</th>
                <th>Status</th>
                <th>Last Seen</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {computers.map((c) => (
                <tr key={c.id}>
                  <td>{c.hostname ?? c.name}</td>
                  <td>{c.os ?? "-"}</td>
                  <td>{c.collector_version ?? "-"}</td>
                  <td>{c.status}</td>
                  <td>{c.last_seen_at ? new Date(c.last_seen_at).toLocaleString() : "-"}</td>
                  <td>
                    {c.status !== "revoked" && (
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => void handleRevoke(c.id)}
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2>My Consents</h2>
        {consents.length === 0 ? (
          <EmptyState title="No consent records" description="No consents recorded yet." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Scope</th>
                <th>Notice Version</th>
                <th>Granted</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {consents.map((c) => {
                const isWithdrawn = Boolean(c.withdrawn_at);
                const validScope =
                  c.scope === "activity_capture" ||
                  c.scope === "learning" ||
                  c.scope === "documents" ||
                  c.scope === "exit_interview"
                    ? c.scope
                    : null;
                return (
                  <tr key={c.id}>
                    <td>{c.scope}</td>
                    <td>{c.notice_version}</td>
                    <td>{new Date(c.granted_at).toLocaleString()}</td>
                    <td>{isWithdrawn ? "Withdrawn" : "Active"}</td>
                    <td>
                      {!isWithdrawn && validScope && (
                        <button
                          type="button"
                          className="btn-secondary"
                          onClick={() => void handleWithdraw(validScope)}
                        >
                          Withdraw
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
