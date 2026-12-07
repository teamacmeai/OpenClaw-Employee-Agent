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
