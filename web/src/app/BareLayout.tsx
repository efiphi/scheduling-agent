import { Outlet } from "react-router";

// Screens before the user is fully set up (login, invite, onboarding): no navigation.
// Login uses the full width; invite and onboarding keep a narrow reading column.
export function BareLayout() {
  return (
    <div className="min-h-dvh bg-canvas text-ink">
      <main className="mx-auto max-w-6xl px-6 py-10 md:px-10">
        <Outlet />
      </main>
    </div>
  );
}
