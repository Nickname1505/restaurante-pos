import { apiRequest } from "./api";
import type {
  CancellationInput, KitchenQueuePage, KitchenStatusUpdate, KitchenTicket, OrderCancellation, OrderLineInput,
  OrderTicket, OrderVisit,
} from "../types/orders";
import type { Product } from "./productService";

export const orderService = {
  visits: (token: string, signal: AbortSignal) => apiRequest<OrderVisit[]>("/api/orders/visits", {
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
  }, token),
  tickets: (token: string, visitId: string, signal: AbortSignal) =>
    apiRequest<OrderTicket[]>(`/api/orders/visits/${visitId}/tickets`, {
      cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
    }, token),
  openDraft: (token: string, visitId: string) => apiRequest<OrderTicket>(`/api/orders/visits/${visitId}/draft`, {
    method: "POST", signal: AbortSignal.timeout(12_000),
  }, token),
  products: (token: string, signal: AbortSignal) => apiRequest<Product[]>("/api/orders/products", {
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
  }, token),
  saveDraft: (token: string, ticketId: string, revision: number, lines: OrderLineInput[]) =>
    apiRequest<OrderTicket>(`/api/orders/tickets/${ticketId}/lines`, {
      method: "PATCH", body: JSON.stringify({ revision, lines }), signal: AbortSignal.timeout(12_000),
    }, token),
  sendTicket: (token: string, ticketId: string, revision: number) => apiRequest<OrderTicket>(`/api/orders/tickets/${ticketId}/send`, {
    method: "POST", body: JSON.stringify({ revision }), signal: AbortSignal.timeout(12_000),
  }, token),
  kitchenQueue: (token: string, page: number, signal: AbortSignal) =>
    apiRequest<KitchenQueuePage>(`/api/orders/kitchen/queue?page=${page}`, {
      cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
    }, token),
  updateKitchenStatus: (token: string, ticketId: string, status: KitchenStatusUpdate) =>
    apiRequest<KitchenTicket>(`/api/orders/kitchen/${ticketId}/status`, {
      method: "PATCH", body: JSON.stringify({ status }), signal: AbortSignal.timeout(12_000),
    }, token),
  deliverTicket: (token: string, ticketId: string) => apiRequest<null>(`/api/orders/tickets/${ticketId}/deliver`, {
    method: "POST", signal: AbortSignal.timeout(12_000),
  }, token),
  cancel: (token: string, ticketId: string, cancellation: CancellationInput) =>
    apiRequest<OrderTicket>(`/api/orders/tickets/${ticketId}/cancel`, {
      method: "POST", body: JSON.stringify(cancellation), signal: AbortSignal.timeout(12_000),
    }, token),
  cancellations: (token: string, signal: AbortSignal) => apiRequest<OrderCancellation[]>("/api/orders/cancellations", {
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
  }, token),
};
