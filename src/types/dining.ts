import type { ReadyTicket, SalonTicket } from "./orders";

export type DiningTableSettings = {
  zone_id: string;
  name: string;
  capacity: number;
};

export type DiningTable = DiningTableSettings & {
  id: string;
  is_active: boolean;
};

export type DiningZone = {
  id: string;
  name: string;
  tables: DiningTable[];
};

export type DiningVisit = {
  id: string;
  people: number;
  opened_at: string;
  opened_by: string;
  closed_at: string | null;
  closed_by: string | null;
};

export type VisitOpen = { visit_id: string; people: number };
export type SalonTable = Pick<DiningTable, "id" | "name" | "capacity"> & {
  visit: DiningVisit | null;
  has_payment?: boolean;
  ready_tickets: ReadyTicket[];
  sent_tickets?: SalonTicket[];
};
export type SalonZone = Omit<DiningZone, "tables"> & { tables: SalonTable[] };
