import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  createStaff,
  disableStaff,
  enableStaff,
  fetchStaff,
  resetStaffPassword,
  updateStaffRole,
} from "../api/client";
import type { StaffMember } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

interface StaffPageProps {
  currentEmployeeId: string;
}

export function StaffPage({ currentEmployeeId }: StaffPageProps) {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [accessRole, setAccessRole] = useState<"manager" | "admin">("manager");
  const [creating, setCreating] = useState(false);

  const [tempPasswordBanner, setTempPasswordBanner] = useState<{
    username: string;
    tempPassword: string;
  } | null>(null);
  const [copied, setCopied] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadStaff = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchStaff();
      setStaff(res.staff);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load staff.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStaff();
  }, [loadStaff]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !displayName.trim()) {
      setActionError("Username and display name are required.");
      return;
    }
    setCreating(true);
    setActionError(null);
    setCopied(false);
    try {
      const created = await createStaff({
        username: username.trim(),
        display_name: displayName.trim(),
        access_role: accessRole,
      });
      setTempPasswordBanner({
        username: created.username,
        tempPassword: created.temp_password,
      });
      setUsername("");
      setDisplayName("");
      await loadStaff();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to create staff.");
    } finally {
      setCreating(false);
    }
  };

  const handleResetPassword = async (member: StaffMember) => {
    setActionError(null);
    setCopied(false);
    try {
      const res = await resetStaffPassword(member.employee_id);
      setTempPasswordBanner({
        username: res.username,
        tempPassword: res.temp_password,
      });
      await loadStaff();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to reset password.");
    }
  };

  const handleToggleDisabled = async (member: StaffMember) => {
    setActionError(null);
    try {
      if (member.disabled_at) {
        await enableStaff(member.employee_id);
      } else {
        await disableStaff(member.employee_id);
      }
      await loadStaff();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to update status.");
    }
  };

  const handleRoleChange = async (member: StaffMember, nextRole: "admin" | "manager") => {
    setActionError(null);
    try {
      await updateStaffRole(member.employee_id, nextRole);
      await loadStaff();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to update role.");
    }
  };

  const handleCopy = async () => {
    if (!tempPasswordBanner) return;
    try {
      await navigator.clipboard.writeText(tempPasswordBanner.tempPassword);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="page">
      <h1>Staff</h1>
      <p className="muted">
        Manage admin and manager accounts. Temporary passwords are shown once.
      </p>

      {tempPasswordBanner && (
        <div className="card" role="status" aria-label="Temporary password">
          <strong>Temporary password for {tempPasswordBanner.username} (shown once):</strong>{" "}
          <code>{tempPasswordBanner.tempPassword}</code>{" "}
          <button type="button" className="btn-secondary" onClick={handleCopy}>
            {copied ? "Copied" : "Copy"}
          </button>{" "}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setTempPasswordBanner(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {actionError && (
        <div className="error-banner" role="alert">
          {actionError}
        </div>
      )}

      <form className="card" onSubmit={handleCreate}>
        <h2>Add staff account</h2>
        <div className="form-row">
          <label htmlFor="staff-username">Username</label>
          <input
            id="staff-username"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="jane.manager"
            disabled={creating}
          />
        </div>
        <div className="form-row">
          <label htmlFor="staff-name">Display name</label>
          <input
            id="staff-name"
            type="text"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="Jane Doe"
            disabled={creating}
          />
        </div>
        <div className="form-row">
          <label htmlFor="staff-role">Role</label>
          <select
            id="staff-role"
            value={accessRole}
            onChange={(e) => setAccessRole(e.target.value as "manager" | "admin")}
            disabled={creating}
          >
            <option value="manager">Manager</option>
            <option value="admin">Admin</option>
          </select>
        </div>
        <button type="submit" className="btn-primary" disabled={creating}>
          {creating ? "Creating..." : "Create staff"}
        </button>
      </form>

      {loading && <LoadingState label="Loading staff..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadStaff} />}
      {!loading && !error && staff.length === 0 && (
        <EmptyState title="No staff accounts" message="Create a manager or admin above." />
      )}
      {!loading && !error && staff.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <th>Username</th>
              <th>Name</th>
              <th>Role</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {staff.map((m) => {
              const isSelf = m.employee_id === currentEmployeeId;
              const isDisabled = Boolean(m.disabled_at);
              return (
                <tr key={m.employee_id}>
                  <td>{m.username}</td>
                  <td>{m.display_name}</td>
                  <td>
                    <select
                      aria-label={`Role for ${m.username}`}
                      value={m.access_role}
                      disabled={isSelf}
                      onChange={(e) =>
                        void handleRoleChange(m, e.target.value as "admin" | "manager")
                      }
                    >
                      <option value="manager">manager</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td>
                    {isDisabled
                      ? "Disabled"
                      : m.must_change_password
                        ? "Must change password"
                        : "Active"}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => void handleResetPassword(m)}
                    >
                      Reset password
                    </button>{" "}
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={isSelf}
                      onClick={() => void handleToggleDisabled(m)}
                    >
                      {isDisabled ? "Enable" : "Disable"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}
