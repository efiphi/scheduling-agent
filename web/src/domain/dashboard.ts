/** The home screen's numbers for the last `days` days (GET /dashboard). Counts only. */
export interface Dashboard {
  days: number;
  waiting: number;
  conversations: number;
  proposals: number;
  approved: number;
  booked: number;
  approvalsWeb: number;
  approvalsWhatsapp: number;
  medianMinutesToApprove: number | null;
  /** Largest first. Each group names the threat IDs it guards against. */
  security: { label: string; count: number; threats: string[] }[];
  securityTotal: number;
  filteredEmailsWeek: number;
}
