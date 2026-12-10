import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import {
  clearStoredToken,
  getStoredToken,
  setStoredToken,
} from "../api/authStorage";
import { ApiError, apiFetch, setUnauthorizedHandler } from "../api/client";
import { renderSafeMarkdown } from "../lib/markdown";

describe("apiFetch 401 handling", () => {
  beforeEach(() => {
    clearStoredToken();
    vi.restoreAllMocks();
  });

  it("clears token and triggers unauthorized handler on 401", async () => {
    setStoredToken("secret-tok", false);
    const onUnauth = vi.fn();
    setUnauthorizedHandler(onUnauth);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "unauthorized", message: "Invalid token", request_id: "req-123" },
          }),
          { status: 401, headers: { "X-Request-ID": "req-123" } },
        ),
      ),
    );

    await expect(apiFetch("/v1/me")).rejects.toThrow(ApiError);
    expect(getStoredToken()).toBeNull();
    expect(onUnauth).toHaveBeenCalledTimes(1);
    setUnauthorizedHandler(null);
  });
});

describe("renderSafeMarkdown", () => {
  it("escapes raw HTML tags as plain text", () => {
    const { container } = render(
      renderSafeMarkdown(
        "# Report\n\nHello <script>alert(1)</script> and **bold** `code`",
      ),
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<script>alert(1)</script>");
    expect(container.querySelector("strong")?.textContent).toBe("bold");
    expect(container.querySelector("code")?.textContent).toBe("code");
  });
});

describe("Role-gated routes", () => {
  beforeEach(() => {
    clearStoredToken();
    vi.restoreAllMocks();
  });

  it("hides manager/admin nav items for employee and blocks /team", async () => {
    setStoredToken("emp-tok", false);
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            employee_id: "e1",
            display_name: "Alice",
            access_role: "employee",
          }),
          { status: 200 },
        ),
      ),
    );

    render(
      <MemoryRouter initialEntries={["/team"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Page not found")).toBeInTheDocument();
    });
    expect(screen.queryByText("Team Summary")).not.toBeInTheDocument();
    expect(screen.queryByText("Org Policy")).not.toBeInTheDocument();
  });

  it("shows admin nav items for admin", async () => {
    setStoredToken("adm-tok", false);
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            employee_id: "a1",
            display_name: "Admin",
            access_role: "admin",
          }),
          { status: 200 },
        ),
      ),
    );

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Org Policy")).toBeInTheDocument();
    });
    expect(screen.getByText("Team Summary")).toBeInTheDocument();
    expect(screen.getByText("Audit Log")).toBeInTheDocument();
  });
});

describe("Login flow", () => {
  beforeEach(() => {
    clearStoredToken();
    vi.restoreAllMocks();
  });

  it("signs in with code and stores token in sessionStorage by default", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            user_token: "tok-abc",
            expires_at: "2026-12-31T00:00:00Z",
            employee: {
              id: "e1",
              display_name: "Alice",
              access_role: "admin",
              username: "alice",
            },
            must_change_password: false,
          }),
          { status: 200 },
        ),
      ),
    );

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Username"), {
      target: { value: "alice" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "ValidPassword!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByText("Alice")).toBeInTheDocument();
    });
    expect(sessionStorage.getItem("oc_user_token")).toBe("tok-abc");
    expect(localStorage.getItem("oc_user_token")).toBeNull();
  });
});
