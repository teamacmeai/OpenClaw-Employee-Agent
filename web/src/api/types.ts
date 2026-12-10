export type AccessRole = "employee" | "manager" | "admin";

export interface MeResponse {
  employee_id: string;
  display_name: string;
  access_role: AccessRole;
}

export interface WebLoginEmployee {
  id: string;
  display_name: string;
  access_role: AccessRole;
}

export interface WebLoginResponse {
  user_token: string;
  expires_at: string;
  employee: WebLoginEmployee;
  access_role: AccessRole;
}

export interface ReportItem {
  id: string;
  employee_id: string;
  day: string;
  facts: Record<string, unknown>;
  report_md: string;
  narrative: string | null;
  narrative_status: string;
  llm_run_id: string | null;
  generated_at: string;
}

export interface ReportListResponse {
  items: ReportItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface ComputerSummary {
  id: string;
  employee_id: string;
  employee_name: string;
  employee_email: string;
  name: string;
  hostname: string | null;
  os: string | null;
  collector_version: string | null;
  last_seen_at: string | null;
  last_batch_at: string | null;
  revoked_at: string | null;
  events_24h: number;
  status: "online" | "stale" | "revoked";
}

export interface ConsentItem {
  id: string;
  employee_id: string;
  scope: string;
  notice_version: string;
  granted_at: string;
  withdrawn_at: string | null;
}

export interface CreateEmployeeRequest {
  name: string;
  email: string;
  access_role: AccessRole;
}

export interface EmployeeResponse {
  id: string;
  name: string;
  email: string;
  access_role: AccessRole;
  created_at: string;
}

export interface CreateEnrollmentCodeRequest {
  employee_id: string;
  kind: "device" | "user_only";
  ttl_hours?: number;
}

export interface EnrollmentCodeResponse {
  id: string;
  code: string;
  employee_id: string;
  kind: string;
  access_role: string;
  expires_at: string;
}

export interface WorkingHours {
  days: string[];
  start: string;
  end: string;
  timezone: string;
}

export interface OrgPolicyPayload {
  work_domains: string[];
  denied_domains: string[];
  denied_apps: string[];
  browser_tracking_enabled: boolean;
  working_hours: WorkingHours;
  notice_version: string;
}

export interface OrgPolicyResponse {
  version: number;
  policy: OrgPolicyPayload;
  updated_at: string;
}

export interface TeamEmployeeSummary {
  employee_id: string;
  display_name: string;
  date: string;
  active_hours: number;
  commit_count: number;
  net_lines: number;
  open_failures: number;
  narrative: string | null;
}

export interface TeamSummaryResponse {
  date: string;
  container: string | null;
  summaries: TeamEmployeeSummary[];
  total_employees: number;
}

export interface ContainerSummary {
  container: string;
  net_lines: number;
  commits_count: number;
  failures_open: number;
  failures_fixed: number;
}

export interface EmployeeSummaryReportResponse {
  employee_id: string;
  display_name: string;
  day: string;
  active_hours: number;
  idle_hours: number;
  total_commits: number;
  total_net_lines: number;
  total_failures_open: number;
  total_failures_fixed: number;
  containers: ContainerSummary[];
  narrative: string | null;
  narrative_status: string;
  generated_at: string;
}

export interface IngestHealthResponse {
  batches_24h: number;
  accepted_events_24h: number;
  status_counts: Record<string, number>;
}

export interface AuditLogItem {
  id: string;
  actor_employee_id: string;
  action: string;
  target_employee_id: string | null;
  resource: string;
  occurred_at: string;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface PasswordLoginResponse {
  user_token: string;
  expires_at: string;
  employee: {
    id: string;
    display_name: string;
    access_role: AccessRole;
    username: string;
  };
  must_change_password: boolean;
}

export interface StaffMember {
  employee_id: string;
  username: string;
  display_name: string;
  access_role: "admin" | "manager";
  must_change_password: boolean;
  failed_attempts: number;
  locked_until: string | null;
  last_login_at: string | null;
  disabled_at: string | null;
  created_at: string | null;
}

export interface CreateStaffRequest {
  username: string;
  display_name: string;
  access_role: "admin" | "manager";
  temp_password?: string;
}

export interface CreateStaffResponse {
  employee_id: string;
  username: string;
  display_name: string;
  access_role: "admin" | "manager";
  temp_password: string;
  must_change_password: boolean;
}

export interface ResetStaffPasswordResponse {
  employee_id: string;
  username: string;
  temp_password: string;
}
