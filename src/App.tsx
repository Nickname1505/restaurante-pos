import { useCallback, useEffect, useRef, useState } from "react";
import { AppHeader } from "./components/AppHeader";
import { BrandLogo } from "./components/BrandLogo";
import { Sidebar } from "./components/Sidebar";
import { useAuth } from "./context/AuthContext";
import { UnsavedChangesContext } from "./context/UnsavedChangesContext";
import { InitialSetupPage } from "./pages/InitialSetupPage";
import { LoginPage } from "./pages/LoginPage";
import { getCurrentPath, routes } from "./routes/routes";
import "./styles/App.css";

function warnBeforeUnload(event: BeforeUnloadEvent) {
  event.preventDefault();
  event.returnValue = true;
}

function App() {
  const auth = useAuth();

  // Guarda la ruta seleccionada y controla el menú lateral en pantallas pequeñas.
  const [currentPath, setCurrentPath] = useState(getCurrentPath);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const restoreMenuFocus = useRef(false);
  const hasUnsavedChanges = useRef(false);

  const reportUnsavedChanges = useCallback((hasChanges: boolean) => {
    hasUnsavedChanges.current = hasChanges;
    if (hasChanges) window.addEventListener("beforeunload", warnBeforeUnload);
    else window.removeEventListener("beforeunload", warnBeforeUnload);
  }, []);

  const confirmDiscard = useCallback(() => {
    if (!hasUnsavedChanges.current) return true;
    if (!window.confirm("Hay cambios sin guardar. ¿Quieres descartarlos?")) return false;
    reportUnsavedChanges(false);
    return true;
  }, [reportUnsavedChanges]);

  useEffect(() => {
    // Si la aplicación inicia sin una ruta, muestra el mapa del salón por defecto.
    if (!window.location.hash) window.history.replaceState(null, "", "#/salon");

    const handleRouteChange = (event: HashChangeEvent) => {
      const nextPath = getCurrentPath();
      if (nextPath === currentPath) return;
      if (!confirmDiscard()) {
        window.history.replaceState(window.history.state, "", event.oldURL);
        return;
      }
      setCurrentPath(nextPath);
    };
    window.addEventListener("hashchange", handleRouteChange);

    // Elimina el evento cuando el componente deja de utilizarse.
    return () => window.removeEventListener("hashchange", handleRouteChange);
  }, [currentPath, confirmDiscard]);

  const allowedRoutes = auth.employee ? routes.filter((route) => auth.canAccess(route.permission)) : [];
  const activeRoute = allowedRoutes.find((route) => route.path === currentPath) ?? allowedRoutes[0];

  useEffect(() => {
    // Redirige a la primera ventana autorizada cuando se intenta abrir una ruta sin permiso.
    if (auth.employee && activeRoute && activeRoute.path !== currentPath) {
      window.location.hash = activeRoute.path;
    }
  }, [activeRoute, auth.employee, currentPath]);

  useEffect(() => {
    if (!isSidebarOpen) {
      if (restoreMenuFocus.current) {
        menuButton.current?.focus();
        restoreMenuFocus.current = false;
      }
      return;
    }

    const narrowScreen = window.matchMedia("(max-width: 900px)");
    const handleResize = () => {
      if (!narrowScreen.matches) setIsSidebarOpen(false);
    };
    narrowScreen.addEventListener("change", handleResize);
    return () => narrowScreen.removeEventListener("change", handleResize);
  }, [isSidebarOpen]);

  if (auth.isLoading) {
    return <main className="startup-screen"><BrandLogo /><strong>Restaurante POS</strong><span>Conectando con el servidor local…</span></main>;
  }

  if (auth.connectionError) {
    return (
      <main className="startup-screen error-screen"><span className="startup-icon">!</span><strong>Servidor local no disponible</strong><p>{auth.connectionError}</p><button type="button" onClick={() => void auth.retryConnection()}>Reintentar conexión</button></main>
    );
  }

  if (auth.needsSetup) return <InitialSetupPage />;
  if (!auth.employee) return <LoginPage />;

  if (!activeRoute) {
    return <main className="startup-screen error-screen"><span className="startup-icon">!</span><strong>Usuario sin módulos asignados</strong><p>Solicita a un administrador que configure tus permisos.</p><button type="button" onClick={auth.logout}>Cambiar usuario</button></main>;
  }

  const ActivePage = activeRoute.component;
  const closeMenu = () => {
    restoreMenuFocus.current = true;
    setIsSidebarOpen(false);
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#pos-main" inert={isSidebarOpen} onClick={(event) => {
        event.preventDefault();
        document.getElementById("pos-main")?.focus();
      }}>Ir al contenido</a>
      <Sidebar
        currentPath={activeRoute.path}
        isOpen={isSidebarOpen}
        onClose={closeMenu}
        employee={auth.employee}
        canAccess={auth.canAccess}
        onNavigate={confirmDiscard}
        onLogout={() => {
          if (!confirmDiscard()) return;
          setIsSidebarOpen(false);
          auth.logout();
        }}
      />
      <div className="app-workspace" inert={isSidebarOpen}>
        <AppHeader pageTitle={activeRoute.label} isMenuOpen={isSidebarOpen} menuButtonRef={menuButton} onOpenMenu={() => setIsSidebarOpen(true)} />
        <main id="pos-main" className="main-content" tabIndex={-1}>
          <UnsavedChangesContext value={{ report: reportUnsavedChanges, confirmDiscard }}>
            <ActivePage />
          </UnsavedChangesContext>
        </main>
      </div>
    </div>
  );
}

export default App;
