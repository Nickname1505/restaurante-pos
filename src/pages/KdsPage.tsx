import { useEffect, useRef, useState } from "react";
import { KitchenFullscreenButton } from "../components/KitchenFullscreenButton";
import { useAuth } from "../context/AuthContext";
import { orderService } from "../services/orderService";
import { kitchenStatusLabels, type KitchenQueuePage, type KitchenStatusUpdate, type KitchenTicket } from "../types/orders";
import "../styles/Orders.css";

const sentTime = new Intl.DateTimeFormat("es-MX", { dateStyle: "short", timeStyle: "medium" });
const countFormat = new Intl.NumberFormat("es-MX");
const closedVisitLabel = "Atención cerrada";
const statusLegend = {
  recibida: `Azul · ${kitchenStatusLabels.recibida}`,
  en_preparacion: `Ámbar · ${kitchenStatusLabels.en_preparacion}`,
  lista: `Verde · ${kitchenStatusLabels.lista}`,
  cancelada: `Rojo · ${kitchenStatusLabels.cancelada}`,
  cerrada: `Gris · ${closedVisitLabel}`,
};

export function KdsPage() {
  const { token } = useAuth();
  const [queue, setQueue] = useState<KitchenQueuePage | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadRequest, setLoadRequest] = useState({ page: 1 });
  const [updating, setUpdating] = useState<string | null>(null);
  const [statusError, setStatusError] = useState("");
  const [notice, setNotice] = useState("");
  const focusAfterUpdate = useRef<string | null>(null);
  const queueStatus = useRef<HTMLParagraphElement>(null);
  const busy = loading || updating !== null;
  const tickets = queue?.tickets;
  const pageStart = queue ? (queue.page - 1) * queue.page_size : 0;
  const firstTicket = countFormat.format(pageStart + 1);
  const lastTicket = countFormat.format(pageStart + (tickets?.length ?? 0));
  const shownTickets = tickets?.length === 1 ? `Comanda ${firstTicket}` : `Comandas ${firstTicket}–${lastTicket}`;

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: number | undefined;
    let page = loadRequest.page;

    async function read(activeToken: string) {
      try {
        const result = await orderService.kitchenQueue(activeToken, page, controller.signal);
        if (controller.signal.aborted) return;
        if (!result || !Array.isArray(result.tickets)) throw new Error("El servidor no devolvió la cola de Cocina.");
        page = result.page;
        setQueue(result);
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
  }, [token, loadRequest]);

  useEffect(() => {
    if (loading || focusAfterUpdate.current === null) return;
    if (document.activeElement === document.body) {
      (document.getElementById(`kitchen-ticket-${focusAfterUpdate.current}`) ?? queueStatus.current)?.focus();
    }
    focusAfterUpdate.current = null;
  }, [loading]);

  function refresh(page = queue?.page ?? loadRequest.page) {
    setLoading(true);
    setLoadRequest({ page });
  }

  function changePage(page: number) {
    if (!queue || busy || page < 1 || page > queue.page_count) return;
    setStatusError("");
    refresh(page);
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
        <p>Las cancelaciones recientes aparecen primero. Las comandas pendientes se ordenan por antigüedad.</p>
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
    {queue && <div className="orders-kitchen-pagebar">
      <p ref={queueStatus} className="orders-amount" tabIndex={-1} role="status">
        {queue.total > 0
          ? `${shownTickets} de ${countFormat.format(queue.total)}`
          : "0 comandas en el monitor"}
        {queue.page_count > 1 && ` · Página ${queue.page} de ${queue.page_count}`}
      </p>
      {queue.page_count > 1 && <nav className="orders-actions orders-kitchen-pagination" aria-label="Paginación de comandas">
        <button type="button" aria-controls="kitchen-ticket-list" aria-disabled={busy || queue.page === 1}
          onClick={() => changePage(queue.page - 1)}>Anterior</button>
        <button type="button" aria-controls="kitchen-ticket-list" aria-disabled={busy || queue.page === queue.page_count}
          onClick={() => changePage(queue.page + 1)}>Siguiente</button>
      </nav>}
    </div>}
    <p className="orders-message" role="status">{notice}</p>
    <p className="orders-error orders-message" role="alert">{statusError}</p>
    {loading && !tickets && <p role="status">Cargando comandas…</p>}
    {error && <p className="orders-error" role="alert">{tickets ? `Se muestran las últimas comandas recibidas. ${error}` : error}</p>}
    {tickets?.length === 0 && !error && <p className="orders-panel">No hay comandas por preparar ni entregar.</p>}
    {Boolean(tickets?.length) && <ul id="kitchen-ticket-list" className="orders-kitchen" aria-label="Comandas de cocina" aria-busy={loading}>
      {tickets?.map((ticket) => <li className="orders-panel orders-kitchen-card" key={ticket.id}
        data-kitchen-status={ticket.visit_closed && ticket.kitchen_status !== "cancelada" ? "cerrada" : ticket.kitchen_status}>
        <div className="orders-kitchen-heading">
          <div>
            <h2 id={`kitchen-ticket-${ticket.id}`} tabIndex={-1}>{ticket.sent_table_name}</h2>
            <p className="orders-muted">{ticket.sent_zone_name}</p>
          </div>
          <time dateTime={ticket.sent_at} className="orders-amount orders-muted">{sentTime.format(new Date(ticket.sent_at))}</time>
        </div>
        <p className="orders-kitchen-status">
          {ticket.visit_closed && ticket.kitchen_status !== "cancelada" ? closedVisitLabel : kitchenStatusLabels[ticket.kitchen_status]}
        </p>
        {ticket.kitchen_status !== "cancelada" && ticket.lines.some((line) => line.cancelled) &&
          <p className="orders-kitchen-cancellation">Hay partidas canceladas</p>}
        <ul className="orders-rows">
          {ticket.lines.map((line) => <li className="orders-kitchen-line" key={line.id}>
            <span className="orders-quantity">{line.quantity} ×</span>
            <div>
              <strong className={line.cancelled ? "orders-cancelled-item" : undefined}>{line.product_name}</strong>
              {line.cancelled && <p className="orders-error">Partida cancelada</p>}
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
