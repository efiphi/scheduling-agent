import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { notConnectedSource } from "../data/source";
import type { Dashboard } from "../domain/dashboard";
import { renderApp } from "../test/render";

const dashboard: Dashboard = {
  days: 30,
  waiting: 2,
  conversations: 12,
  proposals: 10,
  approved: 8,
  booked: 6,
  approvalsWeb: 2,
  approvalsWhatsapp: 6,
  medianMinutesToApprove: 14,
  security: [{ label: "תוכניות שהשומר עצר", count: 3, threats: ["T1", "T5"] }],
  securityTotal: 3,
  filteredEmailsWeek: 40,
};

const source = { ...notConnectedSource, getDashboard: () => Promise.resolve(dashboard) };

describe("overview (UC-A3)", () => {
  it("shows what the agent did, with the waiting count linking to the queue", async () => {
    renderApp("/", source);
    const waiting = await screen.findByRole("link", { name: /מחכות לאישור/ });
    expect(waiting).toHaveAttribute("href", "/queue");
    expect(screen.getByText("6 מתוך 8 אישורים")).toBeInTheDocument(); // the WhatsApp share
    expect(screen.getByText("14 דקות")).toBeInTheDocument();
  });

  it("draws the funnel from request to meeting with each stage's share of the one before", async () => {
    renderApp("/", source);
    const funnel = await screen.findByRole("region", { name: "מבקשה ועד פגישה" });
    expect(within(funnel).getAllByRole("listitem")).toHaveLength(4);
    expect(within(funnel).getByText("75%")).toBeInTheDocument(); // booked 6 of approved 8
  });

  it("shows what the guards stopped with their threat IDs", async () => {
    renderApp("/", source);
    const panel = await screen.findByRole("region", { name: "מה נעצר" });
    expect(within(panel).getByText("תוכניות שהשומר עצר")).toBeInTheDocument();
    expect(within(panel).getByText("T5")).toBeInTheDocument();
  });

  it("says so when there is no data yet", async () => {
    renderApp("/", notConnectedSource);
    expect(await screen.findByText("עוד אין נתונים להצגה.")).toBeInTheDocument();
  });
});
