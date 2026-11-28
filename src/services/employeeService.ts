import type { Employee, EmployeeCreateInput, EmployeeStatus, EmployeeUpdateInput } from "../types/auth";
import { apiRequest } from "./api";

export const employeeService = {
  /** Obtiene empleados activos, suspendidos y dados de baja. */
  list: (token: string) => apiRequest<Employee[]>("/api/employees", {}, token),

  /** Registra un empleado con PIN y permisos iniciales. */
  create: (token: string, employee: EmployeeCreateInput) =>
    apiRequest<Employee>("/api/employees", {
      method: "POST",
      body: JSON.stringify(employee),
    }, token),

  /** Modifica nombre, rol, permisos y opcionalmente el PIN. */
  update: (token: string, employeeId: string, employee: EmployeeUpdateInput) =>
    apiRequest<Employee>(`/api/employees/${employeeId}`, {
      method: "PATCH",
      body: JSON.stringify(employee),
    }, token),

  /** Cambia únicamente el estado operativo del empleado. */
  changeStatus: (token: string, employeeId: string, status: EmployeeStatus) =>
    apiRequest<Employee>(`/api/employees/${employeeId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }, token),

  /** Elimina definitivamente la cuenta seleccionada. */
  remove: (token: string, employeeId: string) =>
    apiRequest<null>(`/api/employees/${employeeId}`, { method: "DELETE" }, token),
};
