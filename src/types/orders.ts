export type OrderVisit = { id: string; table_name: string; zone_name: string; people: number };

export type OrderLineInput = { id: string; product_id: string; quantity: number; note: string };
export type OrderLine = OrderLineInput & { product_name: string; price_cents: number };

export type OrderTicket = {
  id: string;
  visit_id: string;
  created_at: string;
  created_by: string;
  sent_at: string | null;
  sent_by: string | null;
  revision: number;
  lines: OrderLine[];
  total_cents: number;
};

export type KitchenStatusUpdate = "en_preparacion" | "lista";
export type KitchenStatus = "recibida" | KitchenStatusUpdate | "entregada";

export const kitchenStatusLabels: Record<KitchenStatus, string> = {
  recibida: "Recibida", en_preparacion: "En preparación", lista: "Lista", entregada: "Entregada",
};

export type KitchenTicket = {
  id: string;
  sent_at: string;
  sent_by: string;
  sent_table_name: string;
  sent_zone_name: string;
  lines: Pick<OrderLine, "id" | "product_name" | "quantity" | "note">[];
  kitchen_status: KitchenStatus;
  visit_closed: boolean;
  preparation_started_at: string | null;
  preparation_started_by: string | null;
  ready_at: string | null;
  ready_by: string | null;
  delivered_at: string | null;
  delivered_by: string | null;
};

export type ReadyTicket = { id: string; ready_at: string; lines: KitchenTicket["lines"] };
export type SalonTicket = { id: string; kitchen_status: KitchenStatus; status_at: string; lines: KitchenTicket["lines"] };
