import type { IconName } from "../components/ui";

/**
 * The main screens, shared by the bottom nav and the sidebar. Contacts and the daily summary
 * come back here once the api serves them; until then a link would only lead to an empty screen.
 */
export const navItems: readonly { to: string; label: string; icon: IconName }[] = [
  { to: "/", label: "סקירה", icon: "home" },
  { to: "/queue", label: "תור", icon: "queue" },
  { to: "/history", label: "היסטוריה", icon: "history" },
  { to: "/settings", label: "הגדרות", icon: "settings" },
];
