import { Outlet, useLoaderData } from "react-router";

import { StatusBanners } from "../components/StatusBanners";
import type { Account } from "../domain/account";
import { BottomNav } from "./BottomNav";
import { SideNav } from "./SideNav";

// Phones: one column and a bottom nav. Desktop: a sidebar and content that uses the width.
export function AppLayout() {
  const account = useLoaderData<Account | null>();

  return (
    <div className="flex min-h-dvh bg-canvas text-ink">
      <SideNav account={account} />
      <div className="min-w-0 flex-1">
        <StatusBanners account={account} />
        {/* Bottom padding keeps content clear of the fixed bottom nav on phones. */}
        <main className="mx-auto max-w-5xl px-5 pt-8 pb-28 md:px-8 md:pt-10 md:pb-12">
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  );
}
