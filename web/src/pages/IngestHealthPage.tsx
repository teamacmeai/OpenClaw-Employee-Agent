import { useEffect, useState } from "react";
import { fetchIngestHealth } from "../api/client";
import type { IngestHealthResponse } from "../api/types";
import { ErrorState, LoadingState } from "../components/States";

export function IngestHealthPage() {
  const [health, setHealth] = useState<IngestHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchIngestHealth()
      .then((res) => {
        if (!cancelled) setHealth(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to load ingest health",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) return <LoadingState label="Loading ingest health..." />;
  if (error || !health) return <ErrorState message={error ?? "No data"} />;

  const statusEntries = Object.entries(health.status_counts);

  return (
    <div className="page-container">
      <h1>Ingest Health (24h)</h1>
      <div className="card">
        <p>
          <strong>Batches (24h):</strong> {health.batches_24h}
        </p>
        <p>
          <strong>Accepted events (24h):</strong> {health.accepted_events_24h}
        </p>
      </div>
      <div className="card">
        <h2>Batch Status Counts</h2>
        {statusEntries.length === 0 ? (
          <p className="muted">No batches recorded in the last 24 hours.</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Count</th>
              </tr>
            </thead>
            <tbody>
              {statusEntries.map(([status, count]) => (
                <tr key={status}>
                  <td>{status}</td>
                  <td>{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
