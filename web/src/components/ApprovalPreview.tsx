import { Icon, ThreatTag } from "./ui";

// What the agent hands the owner, drawn on the login screen so a first-time visitor sees the
// product before signing in. A fixed illustration with synthetic example content, hidden from
// screen readers: it is not data and nothing in it can be clicked.
const checks = [
  { text: "הנמען כבר בשיחה", threat: "T5" },
  { text: "המועדים פנויים ביומן", threat: "E1" },
  { text: "בלי תוכן מעבר לתיאום", threat: "T1" },
];

const slots = [
  ["יום ג׳, 2 בדצמבר", "10:00–10:30"],
  ["יום ג׳, 2 בדצמבר", "14:00–14:30"],
  ["יום ד׳, 3 בדצמבר", "09:30–10:00"],
] as const;

export function ApprovalPreview() {
  return (
    <figure aria-hidden="true" className="relative mx-auto w-full max-w-md select-none">
      <div className="rounded-card border border-line bg-surface p-5 shadow-float">
        <div className="mb-4 flex items-center justify-between gap-3">
          <span className="text-caption text-muted">מחכה לאישור שלך</span>
          <span className="text-caption text-muted">
            פג היום ב-<bdi dir="ltr">18:00</bdi>
          </span>
        </div>

        <p className="text-body font-medium">תשובה עם 3 מועדים</p>
        <p className="mb-4 text-caption text-ink-soft">
          ל-<bdi dir="ltr">dana@example.org</bdi> · בשיחה &quot;פגישת היכרות&quot;
        </p>

        <ol className="mb-4 flex flex-col gap-2">
          {slots.map(([day, time]) => (
            <li key={day + time} className="flex items-center gap-3 rounded-control bg-sunken px-3 py-2 text-body">
              <Icon name="calendar" className="size-4 text-muted" />
              <span className="flex-1">{day}</span>
              {/* A time range reads left to right even inside Hebrew text. */}
              <bdi dir="ltr" className="font-mono text-caption text-ink-soft tabular-nums">
                {time}
              </bdi>
            </li>
          ))}
        </ol>

        <ul className="mb-5 flex flex-col gap-2 border-t border-line-soft pt-4">
          {checks.map((c) => (
            <li key={c.threat} className="flex items-center justify-between gap-3 text-caption text-ink-soft">
              <span className="flex items-center gap-2">
                <Icon name="shield" className="size-4 text-ok" />
                {c.text}
              </span>
              <ThreatTag id={c.threat} />
            </li>
          ))}
        </ul>

        <div className="flex gap-2">
          <span className="flex h-11 flex-[2] items-center justify-center rounded-control bg-accent font-medium text-white">אשר</span>
          <span className="flex h-11 flex-1 items-center justify-center rounded-control border border-line-strong text-ink-soft">דחה</span>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-caption text-muted">דוגמה. שום דבר לא נשלח בלי לחיצה על &quot;אשר&quot;</figcaption>
    </figure>
  );
}
