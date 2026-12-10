import { useEffect, useState } from "react";
import { ApiError, postPasswordLogin, postWebLogin } from "../api/client";
import { setStoredToken } from "../api/authStorage";
import type { MeResponse } from "../api/types";

interface LoginPageProps {
  onLoginSuccess: (user: MeResponse, mustChangePassword?: boolean) => void;
}

export function LoginPage({ onLoginSuccess }: LoginPageProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [keepSignedIn, setKeepSignedIn] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submitCode = async (rawCode: string, persist: boolean) => {
    const trimmed = rawCode.trim();
    if (!trimmed) {
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await postWebLogin(trimmed);
      setStoredToken(res.user_token, persist);
      onLoginSuccess(
        {
          employee_id: res.employee.id,
          display_name: res.employee.display_name,
          access_role: res.access_role,
        },
        false,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        const reqSuffix = err.requestId ? ` (Request ID: ${err.requestId})` : "";
        setError(`${err.message}${reqSuffix}`);
      } else {
        setError("Sign-in failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlCode = params.get("code");
    if (urlCode) {
      window.history.replaceState({}, document.title, window.location.pathname);
      void submitCode(urlCode, false);
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedUser = username.trim();
    if (!trimmedUser || !password) {
      setError("Please enter your username and password.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await postPasswordLogin(trimmedUser, password);
      setStoredToken(res.user_token, keepSignedIn);
      onLoginSuccess(
        {
          employee_id: res.employee.id,
          display_name: res.employee.display_name,
          access_role: res.employee.access_role,
        },
        res.must_change_password,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        const reqSuffix = err.requestId ? ` (Request ID: ${err.requestId})` : "";
        setError(`${err.message}${reqSuffix}`);
      } else {
        setError("Invalid username or password.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-container">
      <form className="login-card" onSubmit={handleSubmit}>
        <h1>OpenClaw Portal</h1>
        <p className="muted">
          Staff sign in with your username and password.
        </p>
        <p className="muted">
          Employees: open the portal from the OpenClaw desktop app.
        </p>
        <label htmlFor="login-username">Username</label>
        <input
          id="login-username"
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="admin"
          autoComplete="username"
          disabled={submitting}
        />
        <label htmlFor="login-password">Password</label>
        <input
          id="login-password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          disabled={submitting}
        />
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={keepSignedIn}
            onChange={(e) => setKeepSignedIn(e.target.checked)}
            disabled={submitting}
          />
          Keep me signed in
        </label>
        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </div>
  );
}
