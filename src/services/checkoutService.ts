import type { CheckoutVisit, Payment, PaymentRequest, SaleDetail, SalePage, TableBill } from "../types/checkout";
import { apiRequest } from "./api";

const readOptions = (signal: AbortSignal): RequestInit => ({
  cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
});

export const checkoutService = {
  visits: (token: string, signal: AbortSignal) =>
    apiRequest<CheckoutVisit[]>("/api/checkout/visits", readOptions(signal), token),
  bill: (token: string, visitId: string, signal: AbortSignal) =>
    apiRequest<TableBill>(`/api/checkout/visits/${visitId}/bill`, readOptions(signal), token),
  pay: (token: string, visitId: string, payment: PaymentRequest) =>
    apiRequest<Payment>(`/api/checkout/visits/${visitId}/payment`, {
      method: "POST", body: JSON.stringify(payment), signal: AbortSignal.timeout(12_000),
    }, token),
  sales: (token: string, page: number, signal: AbortSignal) =>
    apiRequest<SalePage>(`/api/checkout/sales?page=${page}`, readOptions(signal), token),
  sale: (token: string, visitId: string, signal: AbortSignal) =>
    apiRequest<SaleDetail>(`/api/checkout/sales/${visitId}`, readOptions(signal), token),
};
