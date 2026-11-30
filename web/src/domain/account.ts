// Types for the screens other than the approval queue (docs/04-web-app.md, "other screens").
// In Layer 1 these are replaced by types generated from the API's OpenAPI schema.

import type { ActionKind, Channel, Refusal } from "./actions";

export interface HistoryEntry {
  id: string;
  at: string;
  /** An action the agent took, a settings change, or a security event on the user's own account. */
  kind: ActionKind | "settings_change" | "security_event";
  /** What happened, in plain language. */
  summary: string;
  /** Who decided: the user, or "agent" for calendar-only actions from a direct command. */
  decidedBy?: string;
  channel: Channel;
  contactName?: string;
  /** For a failed or expired action: why it did not go out, and the rule behind it. */
  refusal?: Refusal;
}

export interface Contact {
  id: string;
  /** Unique name the user chose (UC-M9). Missing while the contact waits for a name. */
  name?: string;
  email: string;
}

/** A setting value plus when it last changed and from which channel (UC-A5). */
/**
 * The scheduling settings google-gateway actually uses (UC-A5). Times are "HH:MM" in the
 * user's time zone; days are 0 (Sunday) to 6 (Saturday).
 */
export interface Settings {
  timeZone: string;
  workDays: number[];
  workStart: string;
  workEnd: string;
  /** Pending actions expire at this time on the nearest workday (E7). */
  endOfWorkday: string;
  bufferMinutes: number;
  defaultDurationMinutes: number;
  updatedAt?: string;
  updatedVia?: Channel;
}

export type SaveSettingsResult = { ok: true; settings: Settings } | { ok: false; reason: string };

export type ConnectionStatus = "connected" | "expired" | "disconnected";

export interface Account {
  agentStatus: "active" | "paused";
  google: ConnectionStatus;
  whatsappVerified: boolean;
  whatsappNumber?: string;
  /** Up to two pre-registered numbers the stop code is accepted from (ADR-014). */
  backupNumbers: string[];
  verificationMethod?: "pin" | "secret_question";
  isAdmin: boolean;
  /** The daily LLM spend cap was hit; new emails wait until tomorrow (T24). */
  spendCapReached: boolean;
}

/** Only sender, subject and time are kept, for 7 days (UC-M8, E9). Untrusted text. */
export interface SkippedEmail {
  id: string;
  from: string;
  subject: string;
  receivedAt: string;
}

export interface DailySummary {
  meetingsThisWeek: number;
  awaitingReply: number;
  expiredYesterday: number;
  skippedEmails: SkippedEmail[];
}

/** What the admin sees about a user: setup state only, never their data (UC-A6, T13). */
export interface ManagedUser {
  email: string;
  status: "active" | "paused";
  isAdmin: boolean;
  whatsappVerified: boolean;
  google: ConnectionStatus;
}

/** An invite the admin sent. The link itself is shown once, when it is made (T14). */
export interface Invite {
  id: string;
  email: string;
  status: "pending" | "used" | "expired" | "revoked";
  expiresAt: string;
}
