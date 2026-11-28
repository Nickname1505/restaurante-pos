import { useEffect, useRef, useState } from "react";
import { KitchenFullscreenButton } from "../components/KitchenFullscreenButton";
import { useAuth } from "../context/AuthContext";
import { orderService } from "../services/orderService";
import { kitchenStatusLabels, type KitchenStatusUpdate, type KitchenTicket } from "../types/orders";
import "../styles/Orders.css";

const sentTime = new Intl.DateTimeFormat("es-MX", { dateStyle: "short", timeStyle: "medium" });
const closedVisitLabel = "Atención cerrada";
const statusLegend = {
  recibida: `Azul · ${kitchenStatusLabels.recibida}`,
  en_preparacion: `Ámbar · ${kitchenStatusLabels.en_preparacion}`,
  lista: `Verde · ${kitchenStatusLabels.lista}`,
  cerrada: `Gris · ${closedVisitLabel}`,
};

export function KdsPage() {
  const { token } = useAuth();
  const [tickets, setTickets] = useState<KitchenTicket[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);
  const [updating, setUpdating] = useState<string | null>(null);
  const [statusError, setStatusError] = useState("");
  const [notice, setNotice] = useState("");
  const focusAfterUpdate = useRef<string | null>(null);
  const busy = loading || updating !== null;

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: number | undefined;

    async function read(activeToken: string) {
      try {
        const items = await orderService.kitchen(activeToken, controller.signal);
        if (controller.signal.aborted) return;
        setTickets(items.filter((ticket) => ticket.kitchen_status !== "entregada"));
        setError("");
      } catch (cause) {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudieron cargar las comandas.");
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          timer = window.setTimeout(() => void read(activeToken), 5_000);
        }
      }
    }

    void read(token);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [token, reload]);

  useEffect(() => {
    if (loading || focusAfterUpdate.current === null) return;
    if (document.activeElement === document.body) {
      document.getElementById(`kitchen-ticket-${focusAfterUpdate.current}`)?.focus();
    }
    focusAfterUpdate.current = null;
  }, [loading]);

  function refresh() {
    setLoading(true);
    setReload((value) => value + 1);
  }

  async function updateStatus(ticket: KitchenTicket, target: KitchenStatusUpdate, button: HTMLButtonElement) {
    if (!token || busy || error) return;
    setUpdating(ticket.id);
    setStatusError("");
    setNotice("");
    try {
      const updated = await orderService.updateKitchenStatus(token, ticket.id, target);
      setNotice(`${updated.sent_table_name} · Comanda ${kitchenStatusLabels[updated.kitchen_status].toLocaleLowerCase("es-MX")}.`);
    } catch (cause) {
      setStatusError(cause instanceof Error ? cause.message : "No se pudo actualizar la comanda.");
    } finally {
      if (document.activeElement === button) focusAfterUpdate.current = ticket.id;
      refresh();
      setUpdating(null);
    }
  }

  return <section className="orders-page orders-kitchen-page" aria-labelledby="kitchen-heading">
    <header className="module-heading orders-panel-heading">
      <div>
        <h1 id="kitchen-heading">Monitor de cocina</h1>
        <p>Las pendientes aparecen primero, de la más antigua a la más reciente.</p>
      </div>
      <div className="orders-actions orders-kitchen-controls" role="group" aria-label="Controles del monitor">
        <button type="button" disabled={busy} onClick={() => { setStatusError(""); refresh(); }}>
          {error ? "Reintentar" : "Actualizar"}
        </button>
        <KitchenFullscreenButton />
      </div>
    </header>
    <section className="orders-kitchen-legend" aria-labelledby="kitchen-legend-heading">
      <h2 id="kitchen-legend-heading">Estados de la comanda</h2>
      <ul role="list">
        {Object.entries(statusLegend).map(([status, label]) =>
          <li key={status} data-kitchen-status={status}>{label}</li>)}
      </ul>
    </section>
    <p className="orders-message" role="status">{notice}</p>
    <p className="orders-error orders-message" role="alert">{statusError}</p>
    {loading && !tickets && <p role="status">Cargando comandas…</p>}
    {error && <p className="orders-error" role="alert">{tickets ? `Se muestran las últimas comandas recibidas. ${error}` : error}</p>}
    {tickets?.length === 0 && !error && <p className="orders-panel">No hay comandas por preparar ni entregar.</p>}
    {Boolean(tickets?.length) && <ul className="orders-kitchen" aria-label="Comandas de cocina">
      {tickets?.map((ticket) => <li className="orders-panel orders-kitchen-card" key={ticket.id}
        data-kitchen-status={ticket.visit_closed ? "cerrada" : ticket.kitchen_status}>
        <div className="orders-kitchen-heading">
          <div>
            <h2 id={`kitchen-ticket-${ticket.id}`} tabIndex={-1}>{ticket.sent_table_name}</h2>
            <p className="orders-muted">{ticket.sent_zone_name}</p>
          </div>
          <time dateTime={ticket.sent_at} className="orders-amount orders-muted">{sentTime.format(new Date(ticket.sent_at))}</time>
        </div>
        <p className="orders-kitchen-status">{ticket.visit_closed ? closedVisitLabel : kitchenStatusLabels[ticket.kitchen_status]}</p>
        <ul className="orders-rows">
          {ticket.lines.map((line) => <li className="orders-kitchen-line" key={line.id}>
            <span className="orders-quantity">{line.quantity} ×</span>
            <div>
              <strong>{line.product_name}</strong>
              {line.note && <p className="orders-note orders-kitchen-note">{line.note}</p>}
            </div>
          </li>)}
        </ul>
        <p className="orders-muted">Enviada por {ticket.sent_by}</p>
        {!ticket.visit_closed && (ticket.kitchen_status === "recibida" || ticket.kitchen_status === "en_preparacion") && <button type="button" className="orders-kitchen-action"
          aria-disabled={busy || Boolean(error)}
          onClick={(event) => void updateStatus(ticket, ticket.kitchen_status === "recibida" ? "en_preparacion" : "lista", event.currentTarget)}>
          {updating === ticket.id ? "Actualizando…" : ticket.kitchen_status === "recibida" ? "Iniciar preparación" : "Marcar lista"}
        </button>}
      </li>)}
    </ul>}
  </section>;
}
