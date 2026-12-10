import { clearStoredToken, getStoredToken } from "./authStorage";
import type {
  AuditLogListResponse,
  ComputerSummary,
  ConsentItem,
  CreateEmployeeRequest,
  CreateEnrollmentCodeRequest,
  CreateStaffRequest,
  CreateStaffResponse,
  EmployeeResponse,
  EmployeeSummaryReportResponse,
  EnrollmentCodeResponse,
  IngestHealthResponse,
  MeResponse,
  OrgPolicyPayload,
  OrgPolicyResponse,
  PasswordLoginResponse,
  ReportItem,
  ReportListResponse,
  ResetStaffPasswordResponse,
  StaffMember,
  TeamSummaryResponse,
  WebLoginResponse,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;

  constructor(
    message: string,
    status: number,
    code = "api_error",
    requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const token = getStoredToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(path, { ...init, headers });
  const requestId = response.headers.get("X-Request-ID");

  if (response.status === 401) {
    clearStoredToken();
    if (onUnauthorized) {
      onUnauthorized();
    }
  }

  if (!response.ok) {
    let code = "api_error";
    let message = `Request failed (${response.status})`;
    let bodyRequestId = requestId;
    try {
      const data = (await response.json()) as {
        detail?: string;
        error?: { code?: string; message?: string; request_id?: string };
      };
      if (data.error) {
        code = data.error.code ?? code;
        message = data.error.message ?? message;
        bodyRequestId = data.error.request_id ?? bodyRequestId;
      } else if (data.detail) {
        message = data.detail;
      }
    } catch {
      // Ignore non-JSON error body
    }
    throw new ApiError(message, response.status, code, bodyRequestId);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function fetchMe(): Promise<MeResponse> {
  return apiFetch<MeResponse>("/v1/me");
}

export function postWebLogin(code: string): Promise<WebLoginResponse> {
  return apiFetch<WebLoginResponse>("/v1/web/login", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export function fetchMyReports(params?: {
  from?: string;
  to?: string;
  limit?: number;
  offset?: number;
}): Promise<ReportListResponse> {
  const qs = new URLSearchParams();
  if (params?.from) qs.set("from", params.from);
  if (params?.to) qs.set("to", params.to);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiFetch<ReportListResponse>(`/v1/me/reports${query ? `?${query}` : ""}`);
}

export function fetchMyReport(day: string): Promise<ReportItem> {
  return apiFetch<ReportItem>(`/v1/me/reports/${encodeURIComponent(day)}`);
}

export function fetchMyComputers(): Promise<ComputerSummary[]> {
  return apiFetch<ComputerSummary[]>("/v1/me/computers");
}

export function revokeMyComputer(computerId: string): Promise<ComputerSummary> {
  return apiFetch<ComputerSummary>(
    `/v1/me/computers/${encodeURIComponent(computerId)}/revoke`,
    { method: "POST" },
  );
}

export function fetchMyConsents(): Promise<ConsentItem[]> {
  return apiFetch<ConsentItem[]>("/v1/me/consents");
}

export function withdrawMyConsent(
  scope: "activity_capture" | "learning" | "documents" | "exit_interview",
): Promise<ConsentItem> {
  return apiFetch<ConsentItem>("/v1/me/consents", {
    method: "POST",
    body: JSON.stringify({ scope, action: "withdraw" }),
  });
}

export function createEmployee(
  payload: CreateEmployeeRequest,
): Promise<EmployeeResponse> {
  return apiFetch<EmployeeResponse>("/v1/admin/employees", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createEnrollmentCode(
  payload: CreateEnrollmentCodeRequest,
): Promise<EnrollmentCodeResponse> {
  return apiFetch<EnrollmentCodeResponse>("/v1/admin/enrollment-codes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAdminComputers(): Promise<ComputerSummary[]> {
  return apiFetch<ComputerSummary[]>("/v1/admin/computers");
}

export function revokeAdminComputer(computerId: string): Promise<ComputerSummary> {
  return apiFetch<ComputerSummary>(
    `/v1/admin/computers/${encodeURIComponent(computerId)}/revoke`,
    { method: "POST" },
  );
}

export function fetchOrgPolicy(): Promise<OrgPolicyResponse> {
  return apiFetch<OrgPolicyResponse>("/v1/admin/policy");
}

export function updateOrgPolicy(
  payload: OrgPolicyPayload,
): Promise<OrgPolicyResponse> {
  return apiFetch<OrgPolicyResponse>("/v1/admin/policy", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchTeamSummary(params?: {
  date?: string;
  container?: string;
}): Promise<TeamSummaryResponse> {
  const qs = new URLSearchParams();
  if (params?.date) qs.set("date", params.date);
  if (params?.container) qs.set("container", params.container);
  const query = qs.toString();
  return apiFetch<TeamSummaryResponse>(`/v1/team/summary${query ? `?${query}` : ""}`);
}

export function fetchEmployeeSummary(
  employeeId: string,
  day?: string,
): Promise<EmployeeSummaryReportResponse> {
  const qs = new URLSearchParams();
  if (day) qs.set("day", day);
  const query = qs.toString();
  return apiFetch<EmployeeSummaryReportResponse>(
    `/v1/team/employees/${encodeURIComponent(employeeId)}/report${query ? `?${query}` : ""}`,
  );
}

export function fetchIngestHealth(): Promise<IngestHealthResponse> {
  return apiFetch<IngestHealthResponse>("/v1/admin/ingest-health");
}

export function fetchAuditLog(params?: {
  limit?: number;
  offset?: number;
}): Promise<AuditLogListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiFetch<AuditLogListResponse>(`/v1/admin/audit${query ? `?${query}` : ""}`);
}

export function postPasswordLogin(
  username: string,
  password: string,
): Promise<PasswordLoginResponse> {
  return apiFetch<PasswordLoginResponse>("/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function postLogout(): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>("/v1/auth/logout", {
    method: "POST",
  });
}

export function postChangePassword(
  oldPassword: string,
  newPassword: string,
): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>("/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
  });
}

export function fetchStaff(): Promise<{ staff: StaffMember[] }> {
  return apiFetch<{ staff: StaffMember[] }>("/v1/admin/staff");
}

export function createStaff(body: CreateStaffRequest): Promise<CreateStaffResponse> {
  return apiFetch<CreateStaffResponse>("/v1/admin/staff", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function resetStaffPassword(employeeId: string): Promise<ResetStaffPasswordResponse> {
  return apiFetch<ResetStaffPasswordResponse>(
    `/v1/admin/staff/${encodeURIComponent(employeeId)}/reset-password`,
    { method: "POST" },
  );
}

export function disableStaff(employeeId: string): Promise<{ employee_id: string }> {
  return apiFetch<{ employee_id: string }>(
    `/v1/admin/staff/${encodeURIComponent(employeeId)}/disable`,
    { method: "POST" },
  );
}

export function enableStaff(employeeId: string): Promise<{ employee_id: string }> {
  return apiFetch<{ employee_id: string }>(
    `/v1/admin/staff/${encodeURIComponent(employeeId)}/enable`,
    { method: "POST" },
  );
}

export function updateStaffRole(
  employeeId: string,
  accessRole: "admin" | "manager",
): Promise<{ employee_id: string; display_name: string; access_role: "admin" | "manager" }> {
  return apiFetch<{ employee_id: string; display_name: string; access_role: "admin" | "manager" }>(
    `/v1/admin/staff/${encodeURIComponent(employeeId)}/role`,
    {
      method: "PUT",
      body: JSON.stringify({ access_role: accessRole }),
    },
  );
}
