import { NavLink } from "react-router";

import { Icon } from "../components/ui";
import type { Account } from "../domain/account";
import { navItems } from "./navItems";

// Desktop (md and up): a sidebar on the start side, which is the right in Hebrew.
// The same four screens as the bottom nav, plus the agent's state at the foot.
export function SideNav({ account }: { account: Account | null }) {
  return (
    <aside className="sticky top-0 hidden h-dvh w-64 flex-none flex-col border-e border-line bg-surface px-4 py-6 md:flex">
      <div className="mb-8 flex items-center gap-3 px-2">
        <span className="flex size-8 items-center justify-center rounded-control bg-accent text-white">
          <Icon name="calendar" className="size-4" />
        </span>
        <span className="text-lead font-semibold">סוכן פגישות</span>
      </div>

      <nav aria-label="ניווט ראשי">
        <ul className="flex flex-col gap-1">
          {navItems.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `flex h-9 items-center gap-3 rounded-control px-3 text-body transition-colors duration-150 ease-out ${
                    isActive ? "bg-sunken font-medium text-ink shadow-[inset_0_0_0_1px_var(--color-line)]" : "text-ink-soft hover:bg-sunken hover:text-ink"
                  }`
                }
              >
                <Icon name={item.icon} className="size-[18px] text-muted" />
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <AgentState account={account} />
    </aside>
  );
}

// Whether the agent is working right now. Paused only by the owner (ADR-014).
function AgentState({ account }: { account: Account | null }) {
  if (!account) return null;
  const paused = account.agentStatus === "paused";
  return (
    <div className="mt-auto flex items-center gap-2 rounded-control border border-line px-3 py-2 text-caption text-ink-soft">
      <span aria-hidden="true" className={`size-2 rounded-full ${paused ? "bg-danger" : "bg-ok-dot"}`} />
      {paused ? "הסוכן מושהה" : "הסוכן פעיל"}
    </div>
  );
}
