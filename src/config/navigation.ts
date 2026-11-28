import type { Permission } from "../types/auth";

/** Describe una ventana navegable y el permiso exacto necesario para abrirla. */
export type NavigationItem = {
  path: string;
  label: string;
  icon: string;
  permission: Permission;
};

/** Agrupa las ventanas igual que el menú lateral y el formulario de empleados. */
export type NavigationGroup = {
  title: string;
  items: NavigationItem[];
};

/**
 * Fuente única de navegación y permisos.
 * Agregar una ventana aquí hace que también aparezca como opción al editar empleados.
 */
export const navigationGroups: NavigationGroup[] = [
  {
    title: "Operación",
    items: [
      { path: "/salon", label: "Salón y mesas", icon: "grid", permission: "salon_mesas" },
      { path: "/pedidos", label: "Pedidos y comandas", icon: "receipt", permission: "pedidos_comandas" },
      { path: "/kds", label: "KDS Cocina / Barra", icon: "chef", permission: "kds_cocina_barra" },
      { path: "/caja", label: "Caja y cobro", icon: "cash", permission: "caja_cobro" },
      { path: "/takeout", label: "Domicilio / Llevar", icon: "bag", permission: "takeout" },
    ],
  },
  {
    title: "Gestión y auditoría",
    items: [
      { path: "/ventas", label: "Historial de ventas", icon: "history", permission: "historial_ventas" },
      { path: "/auditoria", label: "Cancelaciones y mermas", icon: "shield", permission: "cancelaciones_mermas" },
      { path: "/cortes", label: "Cierres y cortes", icon: "chart", permission: "cierres_caja" },
      { path: "/impresoras", label: "Monitor de impresoras", icon: "printer", permission: "monitor_impresoras" },
    ],
  },
  {
    title: "Administración",
    items: [
      { path: "/menu/productos", label: "Categorías y productos", icon: "menu", permission: "categorias_productos" },
      { path: "/menu/modificadores", label: "Modificadores", icon: "sliders", permission: "modificadores" },
      { path: "/menu/agotados", label: "Control de agotados", icon: "power", permission: "agotados" },
      { path: "/salon/configuracion", label: "Zonas y mesas", icon: "layout", permission: "zonas_mesas" },
      { path: "/personal/empleados", label: "Empleados", icon: "users", permission: "empleados" },
      { path: "/personal/permisos", label: "Permisos", icon: "key", permission: "permisos" },
      { path: "/reportes", label: "Reportes y métricas", icon: "analytics", permission: "reportes" },
      { path: "/configuracion", label: "Configuración", icon: "settings", permission: "configuracion" },
    ],
  },
];
