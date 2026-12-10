import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { clearStoredToken, setStoredToken } from "../api/authStorage";

describe("CR-03 M2 staff auth and management", () => {
  beforeEach(() => {
    clearStoredToken();
    window.history.replaceState({}, document.title, "/");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows login error on invalid credentials", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "invalid_credentials" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrongpass123" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
  });

  it("enforces forced password change when must_change_password is true", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/v1/auth/login")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user_token: "ocu_test_token",
              expires_at: "2026-12-17T00:00:00Z",
              employee: {
                id: "emp-mgr-1",
                display_name: "Manager One",
                access_role: "manager",
                username: "mgr1",
              },
              must_change_password: true,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/v1/auth/change-password")) {
        return Promise.resolve(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.includes("/v1/me/reports")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0 }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "mgr1" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "TempPass!2026" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByText("Change Password Required")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Current (temporary) password"), {
      target: { value: "TempPass!2026" },
    });
    fireEvent.change(screen.getByLabelText("New password (10-128 characters)"), {
      target: { value: "NewStrongPass!2026" },
    });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "NewStrongPass!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/v1/auth/change-password"),
        expect.objectContaining({ method: "POST" }),
      );
    });
  });

  it("gates /admin/staff to admin and displays temp password once without logging", async () => {
    const logSpy = vi.spyOn(console, "log").mockImplementation(() => {});
    setStoredToken("ocu_mgr_token", false);

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          employee_id: "emp-mgr-1",
          display_name: "Manager",
          access_role: "manager",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(
      <MemoryRouter initialEntries={["/admin/staff"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Page not found")).toBeInTheDocument();
    });

    cleanup();
    clearStoredToken();
    setStoredToken("ocu_admin_token", false);

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/v1/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              employee_id: "emp-admin-1",
              display_name: "Admin",
              access_role: "admin",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/v1/admin/staff") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(
          new Response(JSON.stringify({ staff: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.endsWith("/v1/admin/staff") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              employee_id: "emp-new-1",
              username: "jane.mgr",
              display_name: "Jane",
              access_role: "manager",
              temp_password: "OneTimeTempPassword!99",
              must_change_password: true,
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(
      <MemoryRouter initialEntries={["/admin/staff"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Add staff account")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "jane.mgr" } });
    fireEvent.change(screen.getByLabelText("Display name"), { target: { value: "Jane" } });
    fireEvent.click(screen.getByRole("button", { name: "Create staff" }));

    await waitFor(() => {
      expect(screen.getByText("OneTimeTempPassword!99")).toBeInTheDocument();
    });

    for (const call of logSpy.mock.calls) {
      expect(JSON.stringify(call)).not.toContain("OneTimeTempPassword!99");
    }
  });

  it("keeps employee ?code= login working", async () => {
    window.history.replaceState({}, document.title, "/login?code=EMP-CODE-1234");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/v1/web/login")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user_token: "ocu_emp_token",
              expires_at: "2026-12-17T00:00:00Z",
              employee: { id: "emp-1", display_name: "Employee One" },
              access_role: "employee",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/v1/me/reports")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0 }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(
      <MemoryRouter initialEntries={["/login?code=EMP-CODE-1234"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/v1/web/login"),
        expect.objectContaining({ method: "POST" }),
      );
    });
  });
});
