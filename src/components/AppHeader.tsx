import { useEffect, useState, type Ref } from "react";
import { BrandLogo } from "./BrandLogo";

type AppHeaderProps = {
  onOpenMenu: () => void;
  pageTitle: string;
  isMenuOpen: boolean;
  menuButtonRef: Ref<HTMLButtonElement>;
};

const dateFormat = new Intl.DateTimeFormat("es-MX", { weekday: "short", day: "numeric", month: "short" });
const timeFormat = new Intl.DateTimeFormat("es-MX", { hour: "2-digit", minute: "2-digit" });

export function AppHeader({ onOpenMenu, pageTitle, isMenuOpen, menuButtonRef }: AppHeaderProps) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <header className="app-header">
      <div className="header-title-area">
        <button ref={menuButtonRef} className="menu-trigger" type="button" onClick={onOpenMenu}
          aria-label="Menú" title="Abrir navegación" aria-expanded={isMenuOpen} aria-controls="pos-sidebar">
          <svg aria-hidden="true" viewBox="0 0 24 24" width="24" height="24" fill="none"
            stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <div className="header-brand">
          <BrandLogo />
          <strong>Restaurante POS</strong>
        </div>
        <span className="header-page">{pageTitle}</span>
      </div>
      <time className="date-time" dateTime={now.toISOString()}>
        <span>{dateFormat.format(now)}</span><strong>{timeFormat.format(now)}</strong>
      </time>
    </header>
  );
}
