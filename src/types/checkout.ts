import type { KitchenStatus, OrderTicket, OrderVisit } from "./orders";

export type CheckoutVisit = OrderVisit & { table_id: string };

export type BillTicket = Pick<OrderTicket, "id" | "lines" | "total_cents"> & {
  sent_at: string;
  kitchen_status: KitchenStatus;
};

export type TableBill = {
  tickets: BillTicket[];
  total_cents: number;
  has_draft_lines: boolean;
  version: string;
  payment: Payment | null;
};

export const paymentMethodLabels = {
  efectivo: "Efectivo",
  tarjeta: "Tarjeta",
  transferencia: "Transferencia",
} as const;

export type PaymentMethod = keyof typeof paymentMethodLabels;
export type PaymentRequest = {
  request_id: string;
  bill_version: string;
  method: PaymentMethod;
  received_cents: number | null;
};

export type Payment = {
  visit_id: string;
  table_name: string;
  zone_name: string;
  method: PaymentMethod;
  total_cents: number;
  received_cents: number | null;
  change_cents: number | null;
  paid_at: string;
  paid_by: string;
};

export type SalePage = { sales: Payment[]; has_more: boolean };
export type SaleDetail = { payment: Payment; tickets: BillTicket[] };
