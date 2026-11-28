import type { DiningTable, DiningTableSettings, DiningVisit, DiningZone, SalonZone, VisitOpen } from "../types/dining";
import { apiRequest } from "./api";

const TIMEOUT_MS = 12_000;

export const diningService = {
  readSalon: (token: string, signal: AbortSignal) => apiRequest<SalonZone[]>("/api/dining/salon", {
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(TIMEOUT_MS)]),
  }, token),

  openTable: (token: string, tableId: string, opening: VisitOpen) =>
    apiRequest<DiningVisit>(`/api/dining/tables/${tableId}/visits`, {
      method: "POST",
      body: JSON.stringify(opening),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    }, token),

  releaseTable: (token: string, tableId: string, visitId: string) =>
    apiRequest<DiningVisit>(`/api/dining/tables/${tableId}/visits/${visitId}/release`, {
      method: "POST",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    }, token),

  listZones: (token: string) => apiRequest<DiningZone[]>("/api/dining/zones", {
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),

  createZone: (token: string, name: string) => apiRequest<DiningZone>("/api/dining/zones", {
    method: "POST",
    body: JSON.stringify({ name }),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),

  renameZone: (token: string, id: string, name: string) => apiRequest<Pick<DiningZone, "id" | "name">>(`/api/dining/zones/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),

  deleteZone: (token: string, id: string) => apiRequest<null>(`/api/dining/zones/${id}`, {
    method: "DELETE",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),

  createTable: (token: string, table: DiningTableSettings) => apiRequest<DiningTable>("/api/dining/tables", {
    method: "POST",
    body: JSON.stringify(table),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),

  updateTable: (token: string, id: string, table: Partial<Omit<DiningTable, "id">>) =>
    apiRequest<DiningTable>(`/api/dining/tables/${id}`, {
      method: "PATCH",
      body: JSON.stringify(table),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    }, token),

  deleteTable: (token: string, id: string) => apiRequest<null>(`/api/dining/tables/${id}`, {
    method: "DELETE",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  }, token),
};
