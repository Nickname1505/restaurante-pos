import type { ComponentType } from "react";
import { navigationGroups } from "../config/navigation";
import { AreasPage } from "../pages/AreasPage";
import { AuditLogPage } from "../pages/AuditLogPage";
import { CashClosingsPage } from "../pages/CashClosingsPage";
import { CheckoutPage } from "../pages/CheckoutPage";
import { EmployeesPage } from "../pages/EmployeesPage";
import { KdsPage } from "../pages/KdsPage";
import { ModifiersPage } from "../pages/ModifiersPage";
import { OrdersPage } from "../pages/OrdersPage";
import { PermissionsPage } from "../pages/PermissionsPage";
import { PrintersPage } from "../pages/PrintersPage";
import { ProductsPage } from "../pages/ProductsPage";
import { ReportsPage } from "../pages/ReportsPage";
import { SalesHistoryPage } from "../pages/SalesHistoryPage";
import { SalonPage } from "../pages/SalonPage";
import { SettingsPage } from "../pages/SettingsPage";
import { SoldOutPage } from "../pages/SoldOutPage";
import { TakeoutPage } from "../pages/TakeoutPage";
import type { Permission } from "../types/auth";

/** Ruta lista para renderizar, formada por metadatos de navegación y su componente. */
export type AppRoute = {
  path: string;
  label: string;
  icon: string;
  permission: Permission;
  component: ComponentType;
};

/** Grupo que conserva las secciones visuales del menú lateral. */
export type RouteGroup = { title: string; routes: AppRoute[] };

/** Relaciona cada dirección con la vista React que debe mostrar. */
const routeComponents: Record<string, ComponentType> = {
  "/salon": SalonPage,
  "/pedidos": OrdersPage,
  "/kds": KdsPage,
  "/caja": CheckoutPage,
  "/takeout": TakeoutPage,
  "/ventas": SalesHistoryPage,
  "/auditoria": AuditLogPage,
  "/cortes": CashClosingsPage,
  "/impresoras": PrintersPage,
  "/menu/productos": ProductsPage,
  "/menu/modificadores": ModifiersPage,
  "/menu/agotados": SoldOutPage,
  "/salon/configuracion": AreasPage,
  "/personal/empleados": EmployeesPage,
  "/personal/permisos": PermissionsPage,
  "/reportes": ReportsPage,
  "/configuracion": SettingsPage,
};

/** Combina la configuración compartida con los componentes sin duplicar permisos. */
export const routeGroups: RouteGroup[] = navigationGroups.map((group) => ({
  title: group.title,
  routes: group.items.map((item) => ({ ...item, component: routeComponents[item.path] })),
}));

/** Lista plana utilizada para resolver la ruta activa y sus permisos. */
export const routes = routeGroups.flatMap((group) => group.routes);

/** Lee la ruta hash actual y usa el salón como pantalla inicial. */
export function getCurrentPath() {
  return window.location.hash.slice(1).split("?")[0] || "/salon";
}
