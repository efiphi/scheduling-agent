import { NavLink } from "react-router";

import { Icon } from "../components/ui";
import { navItems } from "./navItems";


// Phones: the four main screens, always reachable by thumb. Desktop uses SideNav instead.
export function BottomNav() {
  return (
    <nav
      aria-label="ניווט ראשי"
      className="fixed inset-x-0 bottom-0 z-10 border-t md:hidden border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur"
    >
      <ul className="mx-auto grid max-w-xl grid-cols-4 gap-1 px-3 pt-2 pb-3">
        {navItems.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex min-h-12 flex-col items-center justify-center gap-1 rounded-control text-xs transition-colors duration-150 ease-out ${
                  isActive ? "font-medium text-accent" : "text-muted hover:text-ink"
                }`
              }
            >
              <Icon name={item.icon} className="size-5" />
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
