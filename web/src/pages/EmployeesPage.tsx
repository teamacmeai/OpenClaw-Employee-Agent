import { useState } from "react";
import { createEmployee, createEnrollmentCode } from "../api/client";
import type {
  AccessRole,
  EmployeeResponse,
  EnrollmentCodeResponse,
} from "../api/types";
import { ErrorState } from "../components/States";

interface EmployeesPageProps {
  currentRole: AccessRole;
}

export function EmployeesPage({ currentRole }: EmployeesPageProps) {
  const isAdmin = currentRole === "admin";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<AccessRole>("employee");
  const [creating, setCreating] = useState(false);
  const [createdEmployee, setCreatedEmployee] =
    useState<EmployeeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [employeeId, setEmployeeId] = useState("");
  const [codeKind, setCodeKind] = useState<"device" | "user_only">("device");
  const [generating, setGenerating] = useState(false);
  const [generatedCode, setGeneratedCode] =
    useState<EnrollmentCodeResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const handleCreateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCreating(true);
    try {
      const emp = await createEmployee({
        name: name.trim(),
        email: email.trim(),
        access_role: isAdmin ? role : "employee",
      });
      setCreatedEmployee(emp);
      setEmployeeId(emp.id);
      setName("");
      setEmail("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create employee");
    } finally {
      setCreating(false);
    }
  };

  const handleGenerateCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCopied(false);
    setGenerating(true);
    try {
      const res = await createEnrollmentCode({
        employee_id: employeeId.trim(),
        kind: isAdmin ? codeKind : "device",
      });
      setGeneratedCode(res);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to generate enrollment code",
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleCopy = async () => {
    if (!generatedCode) return;
    try {
      await navigator.clipboard.writeText(generatedCode.code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="page-container">
      <h1>Employees &amp; Enrollment</h1>
      {error && <ErrorState message={error} />}

      <section className="card">
        <h2>Create Employee</h2>
        <form onSubmit={(e) => void handleCreateEmployee(e)} className="form-grid">
          <label>
            Name
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <label>
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          {isAdmin && (
            <label>
              Role
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as AccessRole)}
              >
                <option value="employee">employee</option>
                <option value="manager">manager</option>
                <option value="admin">admin</option>
              </select>
            </label>
          )}
          <button type="submit" className="btn-primary" disabled={creating}>
            {creating ? "Creating..." : "Create Employee"}
          </button>
        </form>
        {createdEmployee && (
          <p className="success-banner">
            Created {createdEmployee.name} ({createdEmployee.access_role}) — ID:{" "}
            <code>{createdEmployee.id}</code>
          </p>
        )}
      </section>

      <section className="card">
        <h2>Generate Enrollment Code</h2>
        <form onSubmit={(e) => void handleGenerateCode(e)} className="form-grid">
          <label>
            Employee ID
            <input
              type="text"
              value={employeeId}
              onChange={(e) => setEmployeeId(e.target.value)}
              placeholder="UUID"
              required
            />
          </label>
          {isAdmin && (
            <label>
              Code Kind
              <select
                value={codeKind}
                onChange={(e) =>
                  setCodeKind(e.target.value as "device" | "user_only")
                }
              >
                <option value="device">Device code</option>
                <option value="user_only">Manager/User-only code</option>
              </select>
            </label>
          )}
          <button type="submit" className="btn-primary" disabled={generating}>
            {generating ? "Generating..." : "Generate Code"}
          </button>
        </form>

        {generatedCode && (
          <div className="code-once-box" role="status">
            <p>
              <strong>Enrollment code (shown once):</strong>{" "}
              <code>{generatedCode.code}</code>
            </p>
            <p className="muted">
              Kind: {generatedCode.kind} | Expires:{" "}
              {new Date(generatedCode.expires_at).toLocaleString()}
            </p>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => void handleCopy()}
            >
              {copied ? "Copied" : "Copy code"}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
