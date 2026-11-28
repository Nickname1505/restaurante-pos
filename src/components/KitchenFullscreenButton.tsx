import { useEffect, useRef, useState } from "react";

export function KitchenFullscreenButton() {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [changing, setChanging] = useState(false);
  const [error, setError] = useState("");
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const workspace = button.current?.closest(".app-workspace");
    if (!workspace) return;

    const syncFullscreen = () => setIsFullscreen(document.fullscreenElement === workspace);
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && document.fullscreenElement === workspace) {
        event.preventDefault();
        void document.exitFullscreen().catch(() => {
          if (document.fullscreenElement === workspace) setError("No se pudo salir de pantalla completa.");
        });
      }
    };
    document.addEventListener("fullscreenchange", syncFullscreen);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("fullscreenchange", syncFullscreen);
      document.removeEventListener("keydown", handleEscape);
      if (document.fullscreenElement === workspace) void document.exitFullscreen().catch(() => {});
    };
  }, []);

  async function toggleFullscreen() {
    const workspace = button.current?.closest(".app-workspace");
    if (!workspace || changing) return;
    setError("");
    setChanging(true);
    const exiting = document.fullscreenElement === workspace;
    try {
      if (exiting) await document.exitFullscreen();
      else {
        await workspace.requestFullscreen();
        if (!workspace.contains(button.current) && document.fullscreenElement === workspace) {
          await document.exitFullscreen();
        }
      }
    } catch {
      setError(exiting ? "No se pudo salir de pantalla completa." : "No se pudo abrir la pantalla completa.");
    } finally {
      setChanging(false);
    }
  }

  if (!document.fullscreenEnabled) return null;

  const label = isFullscreen ? "Salir de pantalla completa" : "Pantalla completa";
  return <>
    <button ref={button} type="button" className="kitchen-fullscreen-button" aria-disabled={changing}
      onClick={() => void toggleFullscreen()}>
      <svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
        strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
        <path d={isFullscreen ? "M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5" : "M4 9V4h5m11 5V4h-5M4 15v5h5m11-5v5h-5"} />
      </svg>
      <span>{label}</span>
    </button>
    {error && <p className="orders-error kitchen-fullscreen-error" role="alert">{error}</p>}
  </>;
}
