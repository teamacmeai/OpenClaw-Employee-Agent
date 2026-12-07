import { useEffect, useState } from "react";
import { ApiError, postWebLogin } from "../api/client";
import { setStoredToken } from "../api/authStorage";
import type { MeResponse } from "../api/types";

interface LoginPageProps {
  onLoginSuccess: (user: MeResponse) => void;
}

export function LoginPage({ onLoginSuccess }: LoginPageProps) {
  const [code, setCode] = useState("");
  const [keepSignedIn, setKeepSignedIn] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submitCode = async (rawCode: string, persist: boolean) => {
    const trimmed = rawCode.trim();
    if (!trimmed) {
      setError("Please enter a sign-in code.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await postWebLogin(trimmed);
      setStoredToken(res.user_token, persist);
      onLoginSuccess({
        employee_id: res.employee.id,
        display_name: res.employee.display_name,
        access_role: res.access_role,
      });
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
      setCode(urlCode);
      void submitCode(urlCode, false);
    }
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitCode(code, keepSignedIn);
  };

  return (
    <div className="login-container">
      <form className="login-card" onSubmit={handleSubmit}>
        <h1>OpenClaw Portal</h1>
        <p className="muted">
          Enter your one-time sign-in code or manager invitation code.
        </p>
        <label htmlFor="login-code">Sign-in code</label>
        <input
          id="login-code"
          type="text"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          placeholder="XXXX-XXXX-XXXX"
          autoComplete="one-time-code"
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
