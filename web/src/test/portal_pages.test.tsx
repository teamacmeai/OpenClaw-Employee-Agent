import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { setStoredToken } from "../api/authStorage";
import { EmployeesPage } from "../pages/EmployeesPage";
import { OrgPolicyPage } from "../pages/OrgPolicyPage";

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("PH-19 portal pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it("gates manager and admin routes for employee role", async () => {
    setStoredToken("tok-emp");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/v1/me")) {
        return Promise.resolve(
          mockJsonResponse({
            employee_id: "e1",
            display_name: "Alice",
            access_role: "employee",
          }),
        );
      }
      if (url.includes("/v1/me/reports")) {
        return Promise.resolve(
          mockJsonResponse({ items: [], total: 0, limit: 30, offset: 0 }),
        );
      }
      return Promise.resolve(mockJsonResponse({}, 404));
    });

    render(
      <MemoryRouter initialEntries={["/admin/policy"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Page not found")).toBeInTheDocument();
    });
    expect(screen.queryByText("Org Policy")).not.toBeInTheDocument();
    expect(screen.queryByText("Team Summary")).not.toBeInTheDocument();
  });

  it("renders enrollment code once without logging it", async () => {
    const logSpy = vi.spyOn(console, "log").mockImplementation(() => {});
    const infoSpy = vi.spyOn(console, "info").mockImplementation(() => {});

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      mockJsonResponse(
        {
          id: "c1",
          code: "ABCD-EFGH-JKLM",
          employee_id: "11111111-1111-1111-1111-111111111111",
          kind: "device",
          access_role: "employee",
          expires_at: "2026-12-09T00:00:00Z",
        },
        201,
      ),
    );

    render(<EmployeesPage currentRole="admin" />);

    fireEvent.change(screen.getByLabelText("Employee ID"), {
      target: { value: "11111111-1111-1111-1111-111111111111" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Generate Code" }));

    await waitFor(() => {
      expect(screen.getByText("ABCD-EFGH-JKLM")).toBeInTheDocument();
    });
    expect(logSpy).not.toHaveBeenCalled();
    expect(infoSpy).not.toHaveBeenCalled();
  });

  it("validates org policy working hours before saving", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      mockJsonResponse({
        version: 1,
        updated_at: "2026-12-08T00:00:00Z",
        policy: {
          work_domains: ["github.com"],
          denied_domains: [],
          denied_apps: [],
          browser_tracking_enabled: false,
          working_hours: {
            days: ["mon", "tue"],
            start: "09:00",
            end: "18:00",
            timezone: "Asia/Dhaka",
          },
          notice_version: "1.0",
        },
      }),
    );

    render(<OrgPolicyPage />);
    await waitFor(() => {
      expect(screen.getByText("v1")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Start time (HH:MM)"), {
      target: { value: "19:00" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Policy" }));

    expect(
      screen.getByText("Working hours start must be earlier than end."),
    ).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
