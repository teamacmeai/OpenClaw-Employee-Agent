import { useState } from "react";
import { ApiError, postChangePassword } from "../api/client";

interface ChangePasswordPageProps {
  onPasswordChanged: () => void;
  onSignOut: () => void;
}

export function ChangePasswordPage({
  onPasswordChanged,
  onSignOut,
}: ChangePasswordPageProps) {
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oldPassword || !newPassword) {
      setError("Please fill in all password fields.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await postChangePassword(oldPassword, newPassword);
      onPasswordChanged();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Failed to change password.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-container">
      <form className="login-card" onSubmit={handleSubmit}>
        <h1>Change Password Required</h1>
        <p className="muted">
          You must set a new password before continuing.
        </p>
        <label htmlFor="cp-old">Current (temporary) password</label>
        <input
          id="cp-old"
          type="password"
          value={oldPassword}
          onChange={(e) => setOldPassword(e.target.value)}
          autoComplete="current-password"
          disabled={submitting}
        />
        <label htmlFor="cp-new">New password (10-128 characters)</label>
        <input
          id="cp-new"
          type="password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          autoComplete="new-password"
          disabled={submitting}
        />
        <label htmlFor="cp-confirm">Confirm new password</label>
        <input
          id="cp-confirm"
          type="password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          autoComplete="new-password"
          disabled={submitting}
        />
        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Updating..." : "Update password"}
        </button>
        <button
          type="button"
          className="btn-secondary"
          onClick={onSignOut}
          disabled={submitting}
        >
          Sign out
        </button>
      </form>
    </div>
  );
}
