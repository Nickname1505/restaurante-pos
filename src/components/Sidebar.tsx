import { useEffect, useRef } from "react";
import { BrandLogo } from "./BrandLogo";
import { routeGroups } from "../routes/routes";
import type { Employee, Permission } from "../types/auth";
import { roleLabels } from "../types/auth";

type SidebarProps = {
  currentPath: string;
  isOpen: boolean;
  onClose: () => void;
  employee: Employee;
  canAccess: (permission: Permission) => boolean;
  onNavigate: () => boolean;
  onLogout: () => void;
};

const iconPaths: Record<string, string> = {
  grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
  chef: "M7 10a4 4 0 0 1 2-7 4 4 0 0 1 6 0 4 4 0 0 1 2 7v8H7zM7 14h10",
  cash: "M3 6h18v13H3zM7 10h4M16 15h2M3 9h18",
  bag: "M5 8h14l-1 13H6zM9 9V6a3 3 0 0 1 6 0v3",
  history: "M4 12a8 8 0 1 0 2.3-5.7L4 8M4 4v4h4M12 7v5l3 2",
  shield: "M12 3 5 6v5c0 4.6 2.8 8 7 10 4.2-2 7-5.4 7-10V6zM12 8v4M12 16h.01",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  printer: "M7 8V3h10v5M7 17H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-3M7 14h10v7H7z",
  menu: "M4 6h16M4 12h16M4 18h10",
  sliders: "M4 6h5M13 6h7M4 12h9M17 12h3M4 18h3M11 18h9M9 4v4M13 10v4M7 16v4",
  power: "M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0",
  layout: "M3 4h18v16H3zM3 10h18M10 10v10",
  users: "M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 20v-2a4 4 0 0 0-3-3.87M16 2.13a4 4 0 0 1 0 7.75",
  key: "M21 2l-2 2M15.5 7.5l-3 3M14 6a5 5 0 1 0 4 4zM8 14l-6 6M5 17l2 2",
  analytics: "M4 20V10M10 20V4M16 20v-8M22 20H2M4 10l6-6 6 8 5-7",
  settings: "M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3V2.8h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z",
};

function MenuIcon({ name }: { name: string }) {
  // Dibuja el icono correspondiente sin depender de una librería externa.
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <path d={iconPaths[name]} />
    </svg>
  );
}

export function Sidebar({ currentPath, isOpen, onClose, employee, canAccess, onNavigate, onLogout }: SidebarProps) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const employeeInitials = employee.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();

  useEffect(() => {
    if (isOpen) closeButton.current?.focus();
  }, [isOpen]);

  return (
    <>
      {isOpen && <button className="sidebar-overlay" type="button" onClick={onClose} aria-hidden="true" tabIndex={-1} />}
      <aside
        id="pos-sidebar"
        className={isOpen ? "sidebar is-open" : "sidebar"}
        role={isOpen ? "dialog" : undefined}
        aria-modal={isOpen || undefined}
        aria-label={isOpen ? "Menú de navegación" : undefined}
        onKeyDown={(event) => {
          if (isOpen && event.key === "Escape") onClose();
        }}
      >
        <div className="sidebar-brand">
          <BrandLogo />
          <strong>Restaurante POS</strong>
          <button ref={closeButton} className="sidebar-close" onClick={onClose} type="button" aria-label="Cerrar menú">×</button>
        </div>

        <nav className="sidebar-nav" aria-label="Navegación principal">
          {routeGroups.map((group) => {
            const availableRoutes = group.routes.filter((route) => canAccess(route.permission));
            if (availableRoutes.length === 0) return null;

            const links = availableRoutes.map((route) => (
              <a
                className="nav-item"
                href={"#" + route.path}
                key={route.path}
                aria-current={currentPath === route.path ? "page" : undefined}
                onClick={(event) => {
                  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                  if (currentPath !== route.path && !onNavigate()) {
                    event.preventDefault();
                    return;
                  }
                  if (isOpen) onClose();
                }}
              >
                <MenuIcon name={route.icon} />
                <span>{route.label}</span>
              </a>
            ));

            if (group.title === "Operación") {
              return <div className="nav-group" key={group.title}><span className="nav-group-title">{group.title}</span>{links}</div>;
            }

            const isCurrent = availableRoutes.some((route) => route.path === currentPath);
            return (
              <details className="nav-group" key={group.title} open={isCurrent || undefined}>
                <summary className="nav-group-title">{group.title}</summary>
                {links}
              </details>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="admin-profile">
            <span className="admin-avatar" aria-hidden="true">{employeeInitials}</span>
            <div><strong>{employee.name}</strong><small>{roleLabels[employee.role]}</small></div>
          </div>
          <button className="signout-button" type="button" onClick={onLogout}>Cerrar sesión</button>
        </div>
      </aside>
    </>
  );
}
