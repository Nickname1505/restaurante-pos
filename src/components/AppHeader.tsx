import { useEffect, useState, type Ref } from "react";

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
        <button ref={menuButtonRef} className="menu-trigger" type="button" onClick={onOpenMenu} aria-expanded={isMenuOpen} aria-controls="pos-sidebar">
          Menú
        </button>
        <span className="header-page">{pageTitle}</span>
      </div>
      <time className="date-time" dateTime={now.toISOString()}>
        <span>{dateFormat.format(now)}</span><strong>{timeFormat.format(now)}</strong>
      </time>
    </header>
  );
}
