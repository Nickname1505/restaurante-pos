import type { EmployeeCreateInput, EmployeeDirectoryEntry, EmployeeUpdateInput } from "../types/auth";
import { apiRequest } from "./api";

export const employeeService = {
  /** Obtiene empleados activos, suspendidos y dados de baja. */
  list: (token: string) => apiRequest<EmployeeDirectoryEntry[]>("/api/employees", {}, token),

  /** Registra un empleado con PIN y permisos iniciales. */
  create: (token: string, employee: EmployeeCreateInput) =>
    apiRequest<EmployeeDirectoryEntry>("/api/employees", {
      method: "POST",
      body: JSON.stringify(employee),
    }, token),

  /** Aplica cambios a los campos editados si sus valores previos siguen vigentes. */
  update: (token: string, employeeId: string, employee: EmployeeUpdateInput) =>
    apiRequest<EmployeeDirectoryEntry>(`/api/employees/${employeeId}`, {
      method: "PATCH",
      body: JSON.stringify(employee),
    }, token),

  /** Elimina definitivamente la cuenta seleccionada. */
  remove: (token: string, employeeId: string) =>
    apiRequest<null>(`/api/employees/${employeeId}`, { method: "DELETE" }, token),
};
