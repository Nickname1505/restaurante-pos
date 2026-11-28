/** Permiso independiente para cada ventana disponible en el menú lateral. */
export type Permission =
  | "salon_mesas"
  | "pedidos_comandas"
  | "kds_cocina_barra"
  | "caja_cobro"
  | "takeout"
  | "historial_ventas"
  | "cancelaciones_mermas"
  | "cierres_caja"
  | "monitor_impresoras"
  | "categorias_productos"
  | "modificadores"
  | "agotados"
  | "zonas_mesas"
  | "empleados"
  | "permisos"
  | "reportes"
  | "configuracion";

/** Roles iniciales; podrán ampliarse cuando existan puestos adicionales. */
export type EmployeeRole = "gerente" | "cajero" | "mesero" | "cocina" | "administrador";

/**
 * activo: puede iniciar sesión.
 * suspendido: bloqueo temporal y reversible.
 * baja: relación laboral terminada; se conserva para auditoría histórica.
 */
export type EmployeeStatus = "activo" | "suspendido" | "baja";

/** Información pública del empleado devuelta por la API; nunca incluye hashes. */
export type Employee = {
  id: string;
  name: string;
  role: EmployeeRole;
  status: EmployeeStatus;
  permissions: Permission[];
  created_at: string;
  updated_at: string;
};

/** Respuesta del login o de la configuración inicial. */
export type AuthResponse = {
  access_token: string;
  token_type: "bearer";
  employee: Employee;
};

/** Datos obligatorios para registrar un empleado nuevo. */
export type EmployeeCreateInput = {
  name: string;
  role: EmployeeRole;
  pin: string;
  permissions: Permission[];
};

/** Datos editables; un PIN vacío significa que se conservará el actual. */
export type EmployeeUpdateInput = {
  name: string;
  role: EmployeeRole;
  pin?: string;
  permissions: Permission[];
};

/** Etiquetas que se muestran en formularios, tablas y perfil del sidebar. */
export const roleLabels: Record<EmployeeRole, string> = {
  administrador: "Administrador",
  gerente: "Gerente",
  cajero: "Cajero",
  mesero: "Mesero",
  cocina: "Cocina",
};
