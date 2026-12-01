import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { notConnectedSource } from "../data/source";
import { renderApp } from "../test/render";

describe("app shell", () => {
  it("opens on the overview", async () => {
    renderApp("/", notConnectedSource);
    expect(await screen.findByRole("heading", { name: "סקירה" })).toBeInTheDocument();
  });

  it("navigates between the main screens from the bottom nav", async () => {
    const user = userEvent.setup();
    renderApp("/", notConnectedSource);
    // The sidebar and the bottom nav both render here (no CSS in jsdom); a browser shows one.
    const navs = await screen.findAllByRole("navigation", { name: "ניווט ראשי" });
    expect(navs).toHaveLength(2);
    const nav = navs[1] ?? document.body;

    for (const [link, heading] of [
      ["היסטוריה", "היסטוריה"],
      ["הגדרות", "הגדרות"],
      ["תור", "תור אישורים"],
      ["סקירה", "סקירה"],
    ] as const) {
      await user.click(within(nav).getByRole("link", { name: link }));
      expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
    }
  });

  it("shows a not-found page for unknown paths", async () => {
    renderApp("/no-such-page", notConnectedSource);
    expect(await screen.findByRole("heading", { name: "הדף לא נמצא" })).toBeInTheDocument();
  });
});

describe("nav", () => {
  it("has no link to a screen the api does not serve yet", async () => {
    renderApp("/", notConnectedSource);
    const navs = await screen.findAllByRole("navigation", { name: "ניווט ראשי" });
    for (const nav of navs) expect(within(nav).queryByRole("link", { name: "אנשי קשר" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "לסיכום היומי" })).not.toBeInTheDocument();
  });
});
