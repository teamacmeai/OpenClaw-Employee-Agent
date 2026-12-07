import { clearStoredToken, getStoredToken } from "./authStorage";
import type { MeResponse, WebLoginResponse } from "./types";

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
