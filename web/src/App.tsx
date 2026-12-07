import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { clearStoredToken, getStoredToken } from "./api/authStorage";
import { fetchMe, setUnauthorizedHandler } from "./api/client";
import type { AccessRole, MeResponse } from "./api/types";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { LoadingState } from "./components/States";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";

function RequireRole({
  user,
  allowed,
  children,
}: {
  user: MeResponse;
  allowed: AccessRole[];
  children: React.ReactElement;
}) {
  if (!allowed.includes(user.access_role)) {
    return <NotFoundPage />;
  }
  return children;
}

export function App() {
  const [user, setUser] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(() => Boolean(getStoredToken()));

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    fetchMe()
      .then((me) => {
        if (!cancelled) {
          setUser(me);
        }
      })
      .catch(() => {
        if (!cancelled) {
          clearStoredToken();
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSignOut = () => {
    clearStoredToken();
    setUser(null);
  };

  if (loading) {
    return <LoadingState label="Checking session..." />;
  }

  if (!user) {
    return (
      <ErrorBoundary>
        <Routes>
          <Route
            path="/login"
            element={<LoginPage onLoginSuccess={(u) => setUser(u)} />}
          />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout user={user} onSignOut={handleSignOut} />}>
          <Route
            path="/"
            element={
              <PlaceholderPage
                title="My Reports"
                description="Daily reports will appear here in PH-19."
              />
            }
          />
          <Route
            path="/devices"
            element={
              <PlaceholderPage
                title="My Devices"
                description="Device management will appear here in PH-19."
              />
            }
          />
          <Route
            path="/team"
            element={
              <RequireRole user={user} allowed={["manager", "admin"]}>
                <PlaceholderPage
                  title="Team Summary"
                  description="Team reports will appear here in PH-19."
                />
              </RequireRole>
            }
          />
          <Route
            path="/admin/employees"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <PlaceholderPage
                  title="Employees"
                  description="Employee management will appear here in PH-19."
                />
              </RequireRole>
            }
          />
          <Route
            path="/admin/policy"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <PlaceholderPage
                  title="Org Policy"
                  description="Org policy management will appear here in PH-19."
                />
              </RequireRole>
            }
          />
          <Route
            path="/admin/audit"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <PlaceholderPage
                  title="Audit Log"
                  description="Audit log will appear here in PH-19."
                />
              </RequireRole>
            }
          />
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  );
}

export default App;
