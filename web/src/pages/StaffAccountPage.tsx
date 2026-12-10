import { useState } from "react";
import { ApiError, postChangePassword } from "../api/client";
import type { MeResponse } from "../api/types";

interface StaffAccountPageProps {
  user: MeResponse;
  onSignOut: () => void;
}

export function StaffAccountPage({ user, onSignOut }: StaffAccountPageProps) {
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (!oldPassword || !newPassword) {
      setError("Please fill in all password fields.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await postChangePassword(oldPassword, newPassword);
      setOldPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSuccess("Password updated. Other sessions have been signed out.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to change password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page">
      <h1>My Account</h1>
      <p className="muted">
        Signed in as <strong>{user.display_name}</strong> ({user.access_role}).
      </p>

      <form className="card" onSubmit={handleSubmit}>
        <h2>Change password</h2>
        <div className="form-row">
          <label htmlFor="sa-old">Current password</label>
          <input
            id="sa-old"
            type="password"
            value={oldPassword}
            onChange={(e) => setOldPassword(e.target.value)}
            autoComplete="current-password"
            disabled={submitting}
          />
        </div>
        <div className="form-row">
          <label htmlFor="sa-new">New password (10-128 characters)</label>
          <input
            id="sa-new"
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            autoComplete="new-password"
            disabled={submitting}
          />
        </div>
        <div className="form-row">
          <label htmlFor="sa-confirm">Confirm new password</label>
          <input
            id="sa-confirm"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            autoComplete="new-password"
            disabled={submitting}
          />
        </div>
        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}
        {success && <div role="status">{success}</div>}
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Updating..." : "Update password"}
        </button>
      </form>

      <div className="card">
        <h2>Session</h2>
        <button type="button" className="btn-secondary" onClick={onSignOut}>
          Sign out
        </button>
      </div>
    </div>
  );
}
