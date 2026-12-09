import { useEffect, useState } from "react";
import { fetchMyReports } from "../api/client";
import type { ReportItem } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";
import { renderSafeMarkdown } from "../lib/markdown";

export function MyReportsPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchMyReports({ limit: 30 })
      .then((res) => {
        if (!cancelled) {
          setReports(res.items);
          if (res.items.length > 0) {
            setSelectedDay((prev) => prev ?? res.items[0].day);
          }
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load reports");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) return <LoadingState label="Loading reports..." />;
  if (error) return <ErrorState message={error} />;
  if (reports.length === 0) {
    return (
      <EmptyState
        title="No reports yet"
        description="Your daily activity reports will appear here once generated."
      />
    );
  }

  const selected = reports.find((r) => r.day === selectedDay) ?? reports[0];

  return (
    <div className="page-container">
      <h1>My Reports</h1>
      <div className="reports-layout">
        <aside className="reports-list" aria-label="Report days">
          {reports.map((r) => (
            <button
              key={r.id}
              type="button"
              className={r.day === selected.day ? "btn-primary" : "btn-secondary"}
              onClick={() => setSelectedDay(r.day)}
            >
              {r.day}
            </button>
          ))}
        </aside>
        <section className="report-detail card">
          <h2>Report for {selected.day}</h2>
          <p className="muted">
            Narrative status: {selected.narrative_status} | Generated:{" "}
            {new Date(selected.generated_at).toLocaleString()}
          </p>
          <div className="report-markdown">
            {renderSafeMarkdown(selected.report_md)}
          </div>
          {selected.narrative && (
            <div className="report-narrative">
              <h3>Summary</h3>
              {renderSafeMarkdown(selected.narrative)}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
