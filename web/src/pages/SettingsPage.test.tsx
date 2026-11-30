import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { notConnectedSource } from "../data/source";
import type { Settings } from "../domain/account";
import { renderApp } from "../test/render";

const settings: Settings = {
  timeZone: "Asia/Jerusalem",
  workDays: [0, 1, 2, 3, 4],
  workStart: "09:00",
  workEnd: "18:00",
  endOfWorkday: "18:00",
  bufferMinutes: 15,
  defaultDurationMinutes: 30,
};

describe("settings (UC-A5)", () => {
  it("shows the real settings and says when they were never changed", async () => {
    renderApp("/settings", { ...notConnectedSource, getSettings: () => Promise.resolve(settings) });
    expect(await screen.findByText("ראשון, שני, שלישי, רביעי, חמישי")).toBeInTheDocument();
    expect(screen.getByText("ברירות מחדל, עוד לא שונו")).toBeInTheDocument();
  });

  it("edits and saves exactly what the owner changed", async () => {
    const saveSettings = vi.fn((s: Settings) => Promise.resolve({ ok: true as const, settings: s }));
    renderApp("/settings", { ...notConnectedSource, getSettings: () => Promise.resolve(settings), saveSettings });
    await userEvent.click(await screen.findByRole("button", { name: "עריכה" }));
    const end = screen.getByLabelText("סוף יום העבודה (תפוגת אישורים)");
    await userEvent.clear(end);
    await userEvent.type(end, "21:00");
    await userEvent.click(screen.getByRole("checkbox", { name: "חמישי" }));
    await userEvent.click(screen.getByRole("button", { name: "שמירה" }));
    expect(saveSettings).toHaveBeenCalledWith({ ...settings, endOfWorkday: "21:00", workDays: [0, 1, 2, 3] });
    expect(await screen.findByRole("status")).toHaveTextContent("ההגדרות נשמרו");
  });

  it("explains a refusal from the server in plain words", async () => {
    const saveSettings = vi.fn(() => Promise.resolve({ ok: false as const, reason: "end of workday is before work starts" }));
    renderApp("/settings", { ...notConnectedSource, getSettings: () => Promise.resolve(settings), saveSettings });
    await userEvent.click(await screen.findByRole("button", { name: "עריכה" }));
    await userEvent.click(screen.getByRole("button", { name: "שמירה" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("אחרת כל פעולה תפוג מיד");
  });

  it("never sends a week with no workdays", async () => {
    const saveSettings = vi.fn();
    renderApp("/settings", { ...notConnectedSource, getSettings: () => Promise.resolve({ ...settings, workDays: [0] }), saveSettings });
    await userEvent.click(await screen.findByRole("button", { name: "עריכה" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "ראשון" }));
    await userEvent.click(screen.getByRole("button", { name: "שמירה" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("לפחות יום עבודה אחד");
    expect(saveSettings).not.toHaveBeenCalled();
  });
});
