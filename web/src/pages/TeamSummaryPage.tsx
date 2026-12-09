import { useCallback, useEffect, useState } from "react";
import { fetchEmployeeSummary, fetchTeamSummary } from "../api/client";
import type {
  EmployeeSummaryReportResponse,
  TeamSummaryResponse,
} from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";
import { renderSafeMarkdown } from "../lib/markdown";

export function TeamSummaryPage() {
  const [dateFilter, setDateFilter] = useState("");
  const [containerFilter, setContainerFilter] = useState("");
  const [team, setTeam] = useState<TeamSummaryResponse | null>(null);
  const [selectedEmployee, setSelectedEmployee] =
    useState<EmployeeSummaryReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTeam = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTeamSummary({
        date: dateFilter || undefined,
        container: containerFilter.trim() || undefined,
      });
      setTeam(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load team summary");
    } finally {
      setLoading(false);
    }
  }, [dateFilter, containerFilter]);

  useEffect(() => {
    void loadTeam();
  }, [loadTeam]);

  const handleSelectEmployee = async (employeeId: string, day: string) => {
    setDetailLoading(true);
    setError(null);
    try {
      const detail = await fetchEmployeeSummary(employeeId, day);
      setSelectedEmployee(detail);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to load employee summary",
      );
    } finally {
      setDetailLoading(false);
    }
  };

  if (loading && !team) return <LoadingState label="Loading team summary..." />;
  if (error && !team) return <ErrorState message={error} />;

  return (
    <div className="page-container">
      <h1>Team Summary</h1>
      {error && <ErrorState message={error} />}

      <form
        className="card filter-row"
        onSubmit={(e) => {
          e.preventDefault();
          void loadTeam();
        }}
      >
        <label>
          Date
          <input
            type="date"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
          />
        </label>
        <label>
          Container
          <input
            type="text"
            value={containerFilter}
            onChange={(e) => setContainerFilter(e.target.value)}
            placeholder="Optional container"
          />
        </label>
        <button type="submit" className="btn-primary">
          Apply
        </button>
      </form>

      {!team || team.summaries.length === 0 ? (
        <EmptyState
          title="No team summaries"
          description="No team activity summaries are available for this date."
        />
      ) : (
        <section className="card">
          <p className="muted">
            Date: {team.date} | Employees: {team.total_employees}
          </p>
          <table className="data-table">
            <thead>
              <tr>
                <th>Employee</th>
                <th>Active Hours</th>
                <th>Commits</th>
                <th>Net Lines</th>
                <th>Open Failures</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {team.summaries.map((s) => (
                <tr key={s.employee_id}>
                  <td>{s.display_name}</td>
                  <td>{s.active_hours.toFixed(1)}</td>
                  <td>{s.commit_count}</td>
                  <td>{s.net_lines}</td>
                  <td>{s.open_failures}</td>
                  <td>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => void handleSelectEmployee(s.employee_id, s.date)}
                    >
                      View summary
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {detailLoading && <LoadingState label="Loading employee summary..." />}
      {selectedEmployee && !detailLoading && (
        <section className="card">
          <h2>
            {selectedEmployee.display_name} — {selectedEmployee.day}
          </h2>
          <p className="muted">
            Active: {selectedEmployee.active_hours.toFixed(1)}h | Idle:{" "}
            {selectedEmployee.idle_hours.toFixed(1)}h | Commits:{" "}
            {selectedEmployee.total_commits} | Net lines:{" "}
            {selectedEmployee.total_net_lines} | Open failures:{" "}
            {selectedEmployee.total_failures_open} | Fixed failures:{" "}
            {selectedEmployee.total_failures_fixed}
          </p>
          {selectedEmployee.containers.length > 0 && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Container</th>
                  <th>Commits</th>
                  <th>Net Lines</th>
                  <th>Open Failures</th>
                  <th>Fixed Failures</th>
                </tr>
              </thead>
              <tbody>
                {selectedEmployee.containers.map((c) => (
                  <tr key={c.container}>
                    <td>{c.container}</td>
                    <td>{c.commits_count}</td>
                    <td>{c.net_lines}</td>
                    <td>{c.failures_open}</td>
                    <td>{c.failures_fixed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {selectedEmployee.narrative && (
            <div className="report-narrative">
              <h3>Summary</h3>
              {renderSafeMarkdown(selectedEmployee.narrative)}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
