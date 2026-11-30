import type { IconName } from "../components/ui";

/** The four main screens (docs/04-web-app.md), shared by the bottom nav and the sidebar. */
export const navItems: readonly { to: string; label: string; icon: IconName }[] = [
  { to: "/", label: "תור", icon: "queue" },
  { to: "/history", label: "היסטוריה", icon: "history" },
  { to: "/contacts", label: "אנשי קשר", icon: "contacts" },
  { to: "/settings", label: "הגדרות", icon: "settings" },
];
