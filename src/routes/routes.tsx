import type { ComponentType } from "react";
import { SalonPage } from "../pages/SalonPage";
import { OrdersPage } from "../pages/OrdersPage";
import { KdsPage } from "../pages/KdsPage";
import { CheckoutPage } from "../pages/CheckoutPage";
import { TakeoutPage } from "../pages/TakeoutPage";
import { SalesHistoryPage } from "../pages/SalesHistoryPage";
import { AuditLogPage } from "../pages/AuditLogPage";
import { CashClosingsPage } from "../pages/CashClosingsPage";
import { PrintersPage } from "../pages/PrintersPage";
import { ProductsPage } from "../pages/ProductsPage";
import { ModifiersPage } from "../pages/ModifiersPage";
import { SoldOutPage } from "../pages/SoldOutPage";
import { AreasPage } from "../pages/AreasPage";
import { EmployeesPage } from "../pages/EmployeesPage";
import { PermissionsPage } from "../pages/PermissionsPage";
import { ReportsPage } from "../pages/ReportsPage";
import { SettingsPage } from "../pages/SettingsPage";

export type AppRoute = {
  path: string;
  label: string;
  icon: string;
  component: ComponentType;
};

export type RouteGroup = { title: string; routes: AppRoute[] };

export const routeGroups: RouteGroup[] = [
  {
    title: "Operación",
    routes: [
      { path: "/salon", label: "Salón y mesas", icon: "grid", component: SalonPage },
      { path: "/pedidos", label: "Pedidos y comandas", icon: "receipt", component: OrdersPage },
      { path: "/kds", label: "KDS Cocina / Barra", icon: "chef", component: KdsPage },
      { path: "/caja", label: "Caja y cobro", icon: "cash", component: CheckoutPage },
      { path: "/takeout", label: "Domicilio / Llevar", icon: "bag", component: TakeoutPage },
    ],
  },
  {
    title: "Gestión y auditoría",
    routes: [
      { path: "/ventas", label: "Historial de ventas", icon: "history", component: SalesHistoryPage },
      { path: "/auditoria", label: "Cancelaciones y mermas", icon: "shield", component: AuditLogPage },
      { path: "/cortes", label: "Cierres y cortes", icon: "chart", component: CashClosingsPage },
      { path: "/impresoras", label: "Monitor de impresoras", icon: "printer", component: PrintersPage },
    ],
  },
  {
    title: "Administración",
    routes: [
      { path: "/menu/productos", label: "Categorías y productos", icon: "menu", component: ProductsPage },
      { path: "/menu/modificadores", label: "Modificadores", icon: "sliders", component: ModifiersPage },
      { path: "/menu/agotados", label: "Control de agotados", icon: "power", component: SoldOutPage },
      { path: "/salon/configuracion", label: "Zonas y mesas", icon: "layout", component: AreasPage },
      { path: "/personal/empleados", label: "Empleados", icon: "users", component: EmployeesPage },
      { path: "/personal/permisos", label: "Permisos", icon: "key", component: PermissionsPage },
      { path: "/reportes", label: "Reportes y métricas", icon: "analytics", component: ReportsPage },
      { path: "/configuracion", label: "Configuración", icon: "settings", component: SettingsPage },
    ],
  },
];

export const routes = routeGroups.flatMap((group) => group.routes);

export function getCurrentPath() {
  return window.location.hash.replace(/^#/, "") || "/salon";
}
