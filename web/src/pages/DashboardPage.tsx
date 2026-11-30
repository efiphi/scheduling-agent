import { Link, useLoaderData } from "react-router";

import { RefusalNotice, ThreatTag } from "../components/ui";
import type { HistoryEntry } from "../domain/account";
import type { Dashboard } from "../domain/dashboard";
import { channelLabel, historyKindLabel } from "../domain/labels";
import { formatDateTime } from "../lib/time";
import { PageTitle } from "./PageTitle";

const number = new Intl.NumberFormat("he-IL");

/** "3 דקות", "2.5 שעות": a median approval time in words a person reads at a glance. */
function duration(minutes: number): string {
  if (minutes < 1) return "פחות מדקה";
  if (minutes < 60) return `${Math.round(minutes)} דקות`;
  const hours = minutes / 60;
  return hours < 24 ? `${hours.toFixed(1).replace(/\.0$/, "")} שעות` : `${Math.round(hours / 24)} ימים`;
}

function percent(part: number, whole: number): string {
  return whole === 0 ? "—" : `${Math.round((part / whole) * 100)}%`;
}

// UC-A3: the home screen. Most of the work happens in WhatsApp; this is where the owner
// sees the whole picture: what the agent did, how fast they decided, and what was stopped.
export function DashboardPage() {
  const { dashboard, history } = useLoaderData<{ dashboard: Dashboard | null; history: HistoryEntry[] }>();
  const d = dashboard;

  return (
    <section>
      <PageTitle eyebrow={d ? `${d.days} הימים האחרונים` : undefined}>סקירה</PageTitle>

      {!d ? (
        <p className="text-muted">עוד אין נתונים להצגה.</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="מחכות לאישור" value={number.format(d.waiting)} to={d.waiting > 0 ? "/queue" : undefined} accent={d.waiting > 0} />
            <Stat label="פגישות נקבעו" value={number.format(d.booked)} note={`מתוך ${number.format(d.conversations)} שיחות`} />
            <Stat
              label="אושרו בווטסאפ"
              value={percent(d.approvalsWhatsapp, d.approvalsWhatsapp + d.approvalsWeb)}
              note={`${number.format(d.approvalsWhatsapp)} מתוך ${number.format(d.approved)} אישורים`}
            />
            <Stat label="זמן אישור חציוני" value={d.medianMinutesToApprove === null ? "—" : duration(d.medianMinutesToApprove)} note="מההצעה ועד האישור" />
          </div>

          <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Funnel d={d} />
            <SecurityPanel d={d} />
          </div>

          <Recent history={history} />
          <p className="text-caption text-muted">
            בשבוע האחרון הסוכן סינן {number.format(d.filteredEmailsWeek)} מיילים שאינם בקשות לפגישה. הם נשמרים 7 ימים, רק שולח, נושא ושעה.
          </p>
        </div>
      )}
    </section>
  );
}

function Stat({ label, value, note, to, accent = false }: { label: string; value: string; note?: string; to?: string; accent?: boolean }) {
  const body = (
    <>
      <span className="text-caption text-ink-soft">{label}</span>
      <span className={`text-title font-medium tabular-nums ${accent ? "text-accent" : ""}`}>{value}</span>
      {note && <span className="text-caption text-muted">{note}</span>}
    </>
  );
  const box = "flex h-full flex-col gap-1 rounded-card border border-line bg-surface p-4";
  return to ? (
    <Link to={to} className={`${box} transition-colors duration-150 ease-out hover:border-line-strong`}>
      {body}
    </Link>
  ) : (
    <div className={box}>{body}</div>
  );
}

// The main chart: how a meeting request travels from the inbox to the calendar. Each bar is
// that stage's count against the first; only the outcome, a booked meeting, gets the accent.
function Funnel({ d }: { d: Dashboard }) {
  const stages = [
    { label: "שיחות שהסוכן טיפל בהן", value: d.conversations },
    { label: "הצעות מועדים שנכתבו", value: d.proposals },
    { label: "אושרו על ידך", value: d.approved },
    { label: "פגישות נקבעו ביומן", value: d.booked },
  ];
  const top = Math.max(1, ...stages.map((s) => s.value));
  return (
    <section aria-labelledby="funnel-title" className="rounded-card border border-line bg-surface p-5">
      <h2 id="funnel-title" className="text-body font-medium">
        מבקשה ועד פגישה
      </h2>
      <p className="mb-5 text-caption text-muted">שום שלב לא עובר לבא אחריו בלי אישור שלך</p>
      <ol className="flex flex-col gap-4">
        {stages.map((s, i) => {
          const last = i === stages.length - 1;
          const prev = stages[i - 1];
          return (
            <li key={s.label} className="flex flex-col gap-2">
              <div className="flex items-baseline justify-between gap-3 text-caption">
                <span className="text-ink-soft">{s.label}</span>
                <span className="flex items-baseline gap-2">
                  {prev && <span className="text-muted tabular-nums">{percent(s.value, prev.value)}</span>}
                  <span className={`text-body font-medium tabular-nums ${last ? "text-accent" : ""}`}>{number.format(s.value)}</span>
                </span>
              </div>
              {/* The bar fills from the start side, which is the right in Hebrew. */}
              <div className="h-3 overflow-hidden rounded-full bg-sunken">
                <div
                  className={`h-full rounded-full ${last ? "bg-accent" : ["bg-ink-soft/20", "bg-ink-soft/30", "bg-ink-soft/45"][i]}`}
                  style={{ width: `${Math.max(s.value > 0 ? 2 : 0, (s.value / top) * 100)}%` }}
                />
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

// What the deterministic guards stopped, grouped the way the owner thinks about it. The
// threat IDs are the product's signature: each one is a rule in docs/02-threat-model.md.
function SecurityPanel({ d }: { d: Dashboard }) {
  const top = Math.max(1, ...d.security.map((g) => g.count));
  return (
    <section aria-labelledby="security-title" className="rounded-card border border-line bg-surface p-5">
      <h2 id="security-title" className="text-body font-medium">
        מה נעצר
      </h2>
      <p className="mb-4 text-caption text-muted">
        <span className="text-title font-medium text-ink tabular-nums">{number.format(d.securityTotal)}</span> חסימות של כללי אבטחה
      </p>
      {d.security.length === 0 ? (
        <p className="text-caption text-muted">שום ניסיון לא נעצר בתקופה הזאת.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {d.security.map((g) => (
            <li key={g.label} className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-2 text-caption">
                <span className="text-ink-soft">{g.label}</span>
                <span className="font-medium tabular-nums">{number.format(g.count)}</span>
              </div>
              <div className="h-1 overflow-hidden rounded-full bg-sunken">
                <div className="h-full rounded-full bg-ink-soft" style={{ width: `${(g.count / top) * 100}%` }} />
              </div>
              <div className="flex flex-wrap gap-1">
                {g.threats.map((t) => (
                  <ThreatTag key={t} id={t} />
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Recent({ history }: { history: HistoryEntry[] }) {
  const latest = history.slice(0, 5);
  return (
    <section aria-labelledby="recent-title" className="rounded-card border border-line bg-surface p-5">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id="recent-title" className="text-body font-medium">
          פעולות אחרונות
        </h2>
        <Link to="/history" className="text-caption font-medium text-accent hover:underline">
          לכל ההיסטוריה
        </Link>
      </div>
      {latest.length === 0 ? (
        <p className="text-caption text-muted">עוד אין פעולות שהוחלט עליהן.</p>
      ) : (
        <ol className="flex flex-col">
          {latest.map((e) => (
            <li key={e.id} className="flex flex-col gap-1 border-b border-line-soft py-3 first:pt-0 last:border-b-0 last:pb-0">
              <p dir="auto" className="text-body">
                {e.summary}
              </p>
              <p className="text-caption text-muted">
                {formatDateTime(e.at)} · {historyKindLabel(e.kind)} · {channelLabel[e.channel]}
              </p>
              {e.refusal && <RefusalNotice refusal={e.refusal} compact />}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
