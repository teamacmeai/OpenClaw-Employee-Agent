import { useEffect, useState } from "react";
import { fetchAuditLog } from "../api/client";
import type { AuditLogItem } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

export function AuditLogPage() {
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchAuditLog({ limit: 100 })
      .then((res) => {
        if (!cancelled) setItems(res.items);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load audit log");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) return <LoadingState label="Loading audit log..." />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="page-container">
      <h1>Audit Log</h1>
      {items.length === 0 ? (
        <EmptyState
          title="No audit events"
          description="Administrative actions will be recorded here."
        />
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Occurred At</th>
              <th>Action</th>
              <th>Resource</th>
              <th>Actor ID</th>
              <th>Target ID</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td>{new Date(item.occurred_at).toLocaleString()}</td>
                <td>{item.action}</td>
                <td>{item.resource}</td>
                <td>{item.actor_employee_id}</td>
                <td>{item.target_employee_id ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
