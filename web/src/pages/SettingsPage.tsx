import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLoaderData, useRevalidator, useRouteLoaderData } from "react-router";

import { buttonClass } from "../components/styles";
import { Card, Field, Notice } from "../components/ui";
import { useDataSource } from "../data/context";
import type { Account, Settings } from "../domain/account";
import { channelLabel } from "../domain/labels";
import { formatDateTime } from "../lib/time";
import { PageTitle } from "./PageTitle";

const DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"];

// A short list covers the demo and the owner; the current zone is always offered too.
const TIME_ZONES = ["Asia/Jerusalem", "Europe/London", "Europe/Berlin", "America/New_York", "UTC"];

// The api's validation messages (services/api/src/api/main.py, _settings_in), in Hebrew.
const saveErrors: Record<string, string> = {
  "unknown time zone": "אזור הזמן לא מוכר.",
  "the workday must end after it starts": "שעת הסיום חייבת להיות אחרי שעת ההתחלה.",
  "end of workday is before work starts": "סוף יום העבודה לא יכול להיות לפני שהעבודה מתחילה, אחרת כל פעולה תפוג מיד.",
  "login again": "צריך להתחבר שוב עם Google.",
};

function daysText(days: number[]): string {
  return days.map((d) => DAYS[d]).join(", ");
}

// UC-A5: the settings google-gateway uses when it proposes slots and sets expiry.
// Only the signed-in owner changes them, with a CSRF token (invariant 9, T4).
export function SettingsPage() {
  const settings = useLoaderData<Settings | null>();
  const account = useRouteLoaderData<Account | null>("app");
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState(false);

  return (
    <section>
      <PageTitle>הגדרות</PageTitle>
      {saved && <Notice tone="ok">ההגדרות נשמרו. הסוכן משתמש בהן מההצעה הבאה.</Notice>}
      {settings &&
        (editing ? (
          <SettingsForm
            settings={settings}
            onDone={(didSave) => {
              setEditing(false);
              setSaved(didSave);
            }}
          />
        ) : (
          <SettingsView
            settings={settings}
            onEdit={() => {
              setSaved(false);
              setEditing(true);
            }}
          />
        ))}

      <Link to="/settings/security" className="block rounded-control border border-line bg-surface p-4 font-semibold text-accent">
        אבטחה: השהיית הסוכן, קוד עצירה, חשבונות מחוברים ←
      </Link>
      {account?.isAdmin && (
        <Link to="/admin/users" className="mt-3 block rounded-control border border-line bg-surface p-4 font-semibold text-accent">
          ניהול משתמשים: הזמנות ומשתמשים ←
        </Link>
      )}
    </section>
  );
}

function SettingsView({ settings, onEdit }: { settings: Settings; onEdit: () => void }) {
  const changed = settings.updatedAt
    ? `שונה לאחרונה ${formatDateTime(settings.updatedAt)}${settings.updatedVia ? ` · ${channelLabel[settings.updatedVia]}` : ""}`
    : "ברירות מחדל, עוד לא שונו";
  return (
    <Card title="העדפות תיאום" subtitle={changed}>
      <dl>
        <Field label="ימי עבודה">{daysText(settings.workDays)}</Field>
        <Field label="שעות עבודה">
          <bdi>
            {settings.workStart}–{settings.workEnd}
          </bdi>
        </Field>
        <Field label="סוף יום העבודה" hint="פעולות שממתינות לאישור פגות בשעה הזאת">
          <bdi>{settings.endOfWorkday}</bdi>
        </Field>
        <Field label="זמן מעבר בין פגישות">{settings.bufferMinutes} דקות</Field>
        <Field label="משך פגישה ברירת מחדל">{settings.defaultDurationMinutes} דקות</Field>
        <Field label="אזור זמן">
          <bdi>{settings.timeZone}</bdi>
        </Field>
      </dl>
      <div className="mt-3">
        <button type="button" onClick={onEdit} className={buttonClass.secondary}>
          עריכה
        </button>
      </div>
    </Card>
  );
}

function SettingsForm({ settings, onDone }: { settings: Settings; onDone: (saved: boolean) => void }) {
  const source = useDataSource();
  const revalidator = useRevalidator();
  const [draft, setDraft] = useState(settings);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof Settings>(key: K, value: Settings[K]) => setDraft((d) => ({ ...d, [key]: value }));

  function toggleDay(day: number) {
    set("workDays", draft.workDays.includes(day) ? draft.workDays.filter((d) => d !== day) : [...draft.workDays, day].sort());
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (draft.workDays.length === 0) {
      setError("צריך לבחור לפחות יום עבודה אחד.");
      return;
    }
    setBusy(true);
    setError(undefined);
    const result = await source.saveSettings(draft);
    setBusy(false);
    if (result.ok) {
      await revalidator.revalidate();
      onDone(true);
    } else {
      setError(saveErrors[result.reason] ?? "השמירה נכשלה. בדקו את הערכים ונסו שוב.");
    }
  }

  const zones = TIME_ZONES.includes(settings.timeZone) ? TIME_ZONES : [settings.timeZone, ...TIME_ZONES];

  return (
    <Card title="עריכת העדפות תיאום">
      {error && <Notice tone="danger">{error}</Notice>}
      <form onSubmit={(e) => void save(e)} className="flex flex-col gap-4">
        <fieldset>
          <legend className="mb-2 text-ink-soft">ימי עבודה</legend>
          <div className="flex flex-wrap gap-2">
            {DAYS.map((name, day) => (
              <label key={name} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-control border border-line-strong px-3 has-[:checked]:border-accent has-[:checked]:bg-accent-tint">
                <input type="checkbox" checked={draft.workDays.includes(day)} onChange={() => toggleDay(day)} className="accent-accent" />
                {name}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="grid grid-cols-2 gap-3">
          <TimeInput label="תחילת העבודה" value={draft.workStart} onChange={(v) => set("workStart", v)} />
          <TimeInput label="סוף העבודה" value={draft.workEnd} onChange={(v) => set("workEnd", v)} />
        </div>

        <TimeInput
          label="סוף יום העבודה (תפוגת אישורים)"
          value={draft.endOfWorkday}
          onChange={(v) => set("endOfWorkday", v)}
          hint="פעולה שלא אושרה עד השעה הזאת פגה, כדי שלא תאשר משהו שהמצב השתנה מאז (E7). שעה מאוחרת יותר נותנת יותר זמן לאשר."
        />

        <div className="grid grid-cols-2 gap-3">
          <NumberInput label="זמן מעבר (דקות)" value={draft.bufferMinutes} min={0} max={120} step={5} onChange={(v) => set("bufferMinutes", v)} />
          <NumberInput label="משך פגישה (דקות)" value={draft.defaultDurationMinutes} min={10} max={240} step={5} onChange={(v) => set("defaultDurationMinutes", v)} />
        </div>

        <Labeled label="אזור זמן">
          {(id) => (
            <select id={id} value={draft.timeZone} onChange={(e) => set("timeZone", e.target.value)} dir="ltr" className="min-h-12 w-full rounded-control border border-line-strong bg-surface px-3">
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>
          )}
        </Labeled>

        <div className="flex gap-2">
          <button type="submit" disabled={busy} className={`${buttonClass.primary} flex-[2]`}>
            שמירה
          </button>
          <button type="button" disabled={busy} onClick={() => onDone(false)} className={`${buttonClass.secondary} flex-1`}>
            ביטול
          </button>
        </div>
      </form>
    </Card>
  );
}

function Labeled({ label, hint, children }: { label: string; hint?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-ink-soft">
        {label}
      </label>
      {children(id)}
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

function TimeInput({ label, value, onChange, hint }: { label: string; value: string; onChange: (v: string) => void; hint?: string }) {
  return (
    <Labeled label={label} hint={hint}>
      {(id) => (
        <input id={id} type="time" required value={value} onChange={(e) => onChange(e.target.value)} dir="ltr"
          className="min-h-12 w-full rounded-control border border-line-strong bg-surface px-3" />
      )}
    </Labeled>
  );
}

function NumberInput(props: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
  return (
    <Labeled label={props.label}>
      {(id) => (
        <input id={id} type="number" required inputMode="numeric" min={props.min} max={props.max} step={props.step} value={props.value}
          onChange={(e) => props.onChange(Number(e.target.value))} dir="ltr" className="min-h-12 w-full rounded-control border border-line-strong bg-surface px-3" />
      )}
    </Labeled>
  );
}
