import { useCallback, useEffect, useState } from "react";
import { fetchAdminComputers, revokeAdminComputer } from "../api/client";
import type { AccessRole, ComputerSummary } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

interface ComputersPageProps {
  currentRole: AccessRole;
}

export function ComputersPage({ currentRole }: ComputersPageProps) {
  const isAdmin = currentRole === "admin";
  const [computers, setComputers] = useState<ComputerSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAdminComputers();
      setComputers(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load computers");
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
      const updated = await revokeAdminComputer(id);
      setComputers((prev) => prev.map((c) => (c.id === id ? updated : c)));
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to revoke computer");
    }
  };

  if (loading) return <LoadingState label="Loading computers..." />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="page-container">
      <h1>Computers</h1>
      {actionError && <ErrorState message={actionError} />}
      {computers.length === 0 ? (
        <EmptyState
          title="No computers enrolled"
          description="Enrolled employee computers will appear here."
        />
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Employee</th>
              <th>Hostname</th>
              <th>OS</th>
              <th>Collector</th>
              <th>Status</th>
              <th>Last Seen</th>
              <th>Last Batch</th>
              <th>Events (24h)</th>
              {isAdmin && <th>Action</th>}
            </tr>
          </thead>
          <tbody>
            {computers.map((c) => (
              <tr key={c.id}>
                <td>{c.employee_name}</td>
                <td>{c.hostname ?? c.name}</td>
                <td>{c.os ?? "-"}</td>
                <td>{c.collector_version ?? "-"}</td>
                <td>{c.status}</td>
                <td>{c.last_seen_at ? new Date(c.last_seen_at).toLocaleString() : "-"}</td>
                <td>{c.last_batch_at ? new Date(c.last_batch_at).toLocaleString() : "-"}</td>
                <td>{c.events_24h}</td>
                {isAdmin && (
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
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
