import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { clearStoredToken, getStoredToken } from "./api/authStorage";
import { fetchMe, postLogout, setUnauthorizedHandler } from "./api/client";
import type { AccessRole, MeResponse } from "./api/types";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { LoadingState } from "./components/States";
import { AuditLogPage } from "./pages/AuditLogPage";
import { ChangePasswordPage } from "./pages/ChangePasswordPage";
import { ComputersPage } from "./pages/ComputersPage";
import { EmployeesPage } from "./pages/EmployeesPage";
import { IngestHealthPage } from "./pages/IngestHealthPage";
import { LoginPage } from "./pages/LoginPage";
import { MyAccountPage } from "./pages/MyAccountPage";
import { MyReportsPage } from "./pages/MyReportsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OrgPolicyPage } from "./pages/OrgPolicyPage";
import { StaffAccountPage } from "./pages/StaffAccountPage";
import { StaffPage } from "./pages/StaffPage";
import { TeamSummaryPage } from "./pages/TeamSummaryPage";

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
  const [mustChangePassword, setMustChangePassword] = useState(false);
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
    void postLogout().catch(() => {});
    clearStoredToken();
    setUser(null);
    setMustChangePassword(false);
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
            element={
              <LoginPage
                onLoginSuccess={(u, mustChange = false) => {
                  setUser(u);
                  setMustChangePassword(mustChange);
                }}
              />
            }
          />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </ErrorBoundary>
    );
  }

  if (mustChangePassword) {
    return (
      <ErrorBoundary>
        <ChangePasswordPage
          onPasswordChanged={() => setMustChangePassword(false)}
          onSignOut={handleSignOut}
        />
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout user={user} onSignOut={handleSignOut} />}>
          <Route path="/" element={<MyReportsPage />} />
          <Route
            path="/account"
            element={
              user.access_role === "employee" ? (
                <MyAccountPage />
              ) : (
                <StaffAccountPage user={user} onSignOut={handleSignOut} />
              )
            }
          />
          <Route path="/devices" element={<Navigate to="/account" replace />} />
          <Route
            path="/admin/staff"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <StaffPage currentEmployeeId={user.employee_id} />
              </RequireRole>
            }
          />
          <Route
            path="/team"
            element={
              <RequireRole user={user} allowed={["manager", "admin"]}>
                <TeamSummaryPage />
              </RequireRole>
            }
          />
          <Route
            path="/admin/employees"
            element={
              <RequireRole user={user} allowed={["manager", "admin"]}>
                <EmployeesPage currentRole={user.access_role} />
              </RequireRole>
            }
          />
          <Route
            path="/admin/computers"
            element={
              <RequireRole user={user} allowed={["manager", "admin"]}>
                <ComputersPage currentRole={user.access_role} />
              </RequireRole>
            }
          />
          <Route
            path="/admin/ingest-health"
            element={
              <RequireRole user={user} allowed={["manager", "admin"]}>
                <IngestHealthPage />
              </RequireRole>
            }
          />
          <Route
            path="/admin/policy"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <OrgPolicyPage />
              </RequireRole>
            }
          />
          <Route
            path="/admin/audit"
            element={
              <RequireRole user={user} allowed={["admin"]}>
                <AuditLogPage />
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
