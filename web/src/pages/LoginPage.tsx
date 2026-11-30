import { useSearchParams } from "react-router";

import { ApprovalPreview } from "../components/ApprovalPreview";
import { Icon, Notice, type IconName } from "../components/ui";
import { buttonClass } from "../components/styles";

// The api sends refused logins back here with a short code; only known codes are shown (T19).
const errors: Record<string, string> = {
  not_invited: "החשבון הזה לא מוזמן למערכת. ההצטרפות היא דרך קישור הזמנה, עם החשבון שאליו נשלחה.",
  failed: "ההתחברות לא הושלמה. נסו שוב.",
};

const promises: readonly { icon: IconName; text: string }[] = [
  { icon: "check", text: "כל שליחה מחכה לאישור שלך" },
  { icon: "shield", text: "אין לו הרשאה למחוק מיילים" },
  { icon: "pause", text: "אפשר לעצור אותו בכל רגע" },
];

// Sign-in is Google only (OpenID Connect, identity scopes only — ADR-010). No passwords.
// Desktop: the promise and the button on the start side, the product itself beside them.
export function LoginPage() {
  const [params] = useSearchParams();
  const error = errors[params.get("error") ?? ""];

  return (
    <section className="grid min-h-[calc(100dvh-5rem)] items-center gap-12 lg:grid-cols-2 lg:gap-16">
      <div className="flex max-w-lg flex-col gap-8">
        <span className="flex size-12 items-center justify-center rounded-card bg-accent text-white">
          <Icon name="calendar" className="size-6" />
        </span>
        <div className="flex flex-col gap-3">
          <h1 className="text-display font-semibold lg:text-[3.25rem] lg:leading-[3.75rem]">סוכן פגישות</h1>
          <p className="text-lead text-ink-soft">
            קורא את המייל, מציע מועדים מהיומן שלך, ופועל רק אחרי שאישרת. כניסה עם חשבון Google. אין סיסמאות במערכת.
          </p>
        </div>
        <ul className="flex flex-col gap-3">
          {promises.map((p) => (
            <li key={p.text} className="flex items-center gap-3 text-body">
              <span className="flex size-8 flex-none items-center justify-center rounded-control bg-accent-soft text-accent">
                <Icon name={p.icon} className="size-4" />
              </span>
              {p.text}
            </li>
          ))}
        </ul>
        <div className="flex flex-col gap-3">
          {error && <Notice tone="danger">{error}</Notice>}
          {/* A full page navigation: the API redirects to Google and back (ADR-010). */}
          <a href="/api/auth/google/login" className={`${buttonClass.primary} h-12`}>
            התחברות עם Google
          </a>
          <p className="text-caption text-muted">ההצטרפות היא בהזמנה בלבד. ההתחברות מבקשת רק את הזהות שלך, בלי גישה למייל.</p>
        </div>
      </div>
      <ApprovalPreview />
    </section>
  );
}
