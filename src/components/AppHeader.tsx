import { useEffect, useState } from "react";

type AppHeaderProps = {
  onOpenMenu: () => void;
  pageTitle: string;
};

export function AppHeader({ onOpenMenu, pageTitle }: AppHeaderProps) {
  // Guarda la fecha y hora actuales para mostrarlas en el encabezado.
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    // Actualiza el reloj cada 30 segundos sin necesidad de recargar la aplicación.
    const timer = window.setInterval(() => setNow(new Date()), 30_000);

    // Detiene el temporizador cuando el encabezado deja de utilizarse.
    return () => window.clearInterval(timer);
  }, []);

  // Convierte la fecha al formato corto utilizado en México.
  const formattedDate = new Intl.DateTimeFormat("es-MX", {
    weekday: "short", day: "numeric", month: "short",
  }).format(now).replace(/\./g, "");

  // Convierte la hora al formato local de horas y minutos.
  const formattedTime = new Intl.DateTimeFormat("es-MX", {
    hour: "2-digit", minute: "2-digit",
  }).format(now);

  return (
    <header className="app-header">
      <div className="header-title-area">
        <button className="menu-trigger" type="button" onClick={onOpenMenu} aria-label="Abrir menú">
          <span /><span /><span />
        </button>
        <div>
          <span className="header-context">Panel administrativo</span>
          <h2>{pageTitle}</h2>
        </div>
      </div>

      <div className="header-center">
        <div className="business-status"><span className="status-dot" />Turno abierto</div>
        <span className="header-divider" />
        <div className="date-time">
          <span>{formattedDate}</span><strong>{formattedTime}</strong>
        </div>
      </div>

      <button className="notification-button" type="button" aria-label="Notificaciones">
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M14.2 21h-4.4" />
        </svg>
        <span>2</span>
      </button>
    </header>
  );
}
