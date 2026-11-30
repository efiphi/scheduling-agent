import { useState } from "react";
import { useLoaderData } from "react-router";

import { Empty, RefusalNotice } from "../components/ui";
import type { HistoryEntry } from "../domain/account";
import type { Channel } from "../domain/actions";
import { channelLabel, historyKindLabel } from "../domain/labels";
import { formatDateTime } from "../lib/time";
import { PageTitle } from "./PageTitle";

// UC-A3: what was done, why, who approved, from which channel and when.
// Filtering runs on the loaded list; date-range and contact filters come with the API.
export function HistoryPage() {
  const entries = useLoaderData<HistoryEntry[]>();
  const [channel, setChannel] = useState<Channel | "all">("all");
  const shown = entries
    .filter((e) => channel === "all" || e.channel === channel)
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));

  return (
    <section>
      <PageTitle>היסטוריה</PageTitle>
      <label className="mb-5 flex items-center gap-3 text-sm font-medium">
        ערוץ
        <select
          value={channel}
          onChange={(e) => setChannel(e.target.value as Channel | "all")}
          className="min-h-11 rounded-control border border-line-strong bg-surface px-3 text-body font-normal"
        >
          <option value="all">הכל</option>
          {(Object.keys(channelLabel) as Channel[]).map((c) => (
            <option key={c} value={c}>
              {channelLabel[c]}
            </option>
          ))}
        </select>
      </label>

      {shown.length === 0 ? (
        <Empty>עדיין אין פעולות בהיסטוריה.</Empty>
      ) : (
        <ol className="flex flex-col overflow-hidden rounded-card border border-line bg-surface">
          {shown.map((e) => (
            <li key={e.id} className="flex flex-col gap-0.5 border-b border-line-soft p-4 last:border-b-0">
              <p dir="auto" className="text-body font-semibold">
                {e.summary}
              </p>
              <p className="text-caption text-muted">
                {formatDateTime(e.at)} · {historyKindLabel(e.kind)} · {channelLabel[e.channel]}
              </p>
              {(e.decidedBy || e.contactName) && (
                <p className="text-caption text-muted">
                  {e.contactName && <span>איש קשר: {e.contactName}. </span>}
                  {e.decidedBy && <span>אישר: {e.decidedBy}</span>}
                </p>
              )}
              {e.refusal && (
                <div className="mt-2">
                  <RefusalNotice refusal={e.refusal} compact />
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
