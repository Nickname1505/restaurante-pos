import { useEffect, useState } from "react";
import { AppHeader } from "./components/AppHeader";
import { Sidebar } from "./components/Sidebar";
import { getCurrentPath, routes } from "./routes/routes";
import "./styles/App.css";

function App() {
  // Guarda la ruta seleccionada y controla el menú lateral en pantallas pequeñas.
  const [currentPath, setCurrentPath] = useState(getCurrentPath);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  useEffect(() => {
    // Si la aplicación inicia sin una ruta, muestra el mapa del salón por defecto.
    if (!window.location.hash) window.history.replaceState(null, "", "#/salon");

    // Actualiza la vista cuando el usuario navega desde el menú lateral.
    const handleRouteChange = () => setCurrentPath(getCurrentPath());
    window.addEventListener("hashchange", handleRouteChange);

    // Elimina el evento cuando el componente deja de utilizarse.
    return () => window.removeEventListener("hashchange", handleRouteChange);
  }, []);

  // Busca la configuración de la ruta actual y usa la primera como respaldo.
  const activeRoute = routes.find((route) => route.path === currentPath) ?? routes[0];

  // Obtiene el componente que corresponde a la opción activa del menú.
  const ActivePage = activeRoute.component;

  return (
    <div className="app-shell">
      <Sidebar currentPath={activeRoute.path} isOpen={isSidebarOpen} onClose={() => setIsSidebarOpen(false)} />
      <div className="app-workspace">
        <AppHeader pageTitle={activeRoute.label} onOpenMenu={() => setIsSidebarOpen(true)} />
        <main className="main-content"><ActivePage /></main>
      </div>
    </div>
  );
}

export default App;
