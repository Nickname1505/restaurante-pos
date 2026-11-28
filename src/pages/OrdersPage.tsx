import { useContext, useEffect, useState, useSyncExternalStore } from "react";
import { OrderDraft } from "../components/orders/OrderDraft";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { orderService } from "../services/orderService";
import type { OrderTicket, OrderVisit } from "../types/orders";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";

const timeFormat = new Intl.DateTimeFormat("es-MX", { hour: "numeric", minute: "2-digit" });

function visitFromLocation() {
  return new URLSearchParams(window.location.hash.split("?")[1]).get("visita") ?? "";
}

function subscribeToHash(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

function VisitTickets({ visit, token }: { visit: OrderVisit; token: string }) {
  const [tickets, setTickets] = useState<OrderTicket[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [reload, setReload] = useState(0);
  const draft = tickets?.find((ticket) => !ticket.sent_at);
  const sent = tickets?.filter((ticket) => ticket.sent_at).reverse() ?? [];

  useEffect(() => {
    const controller = new AbortController();
    orderService.tickets(token, visit.id, controller.signal).then(
      (items) => { if (!controller.signal.aborted) setTickets(items); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, visit.id, reload]);

  async function openDraft() {
    if (saving) return;
    setSaving(true);
    setError("");
    try {
      const ticket = await orderService.openDraft(token, visit.id);
      setTickets((current) => [...(current ?? []).filter((item) => item.id !== ticket.id), ticket]);
      setNotice("Comanda abierta.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo abrir la comanda.");
    } finally {
      setSaving(false);
    }
  }

  function reloadTickets() {
    setError("");
    setNotice("");
    setTickets(null);
    setReload((value) => value + 1);
  }

  function updateTicket(updated: OrderTicket) {
    setTickets((current) => current?.map((item) => item.id === updated.id ? updated : item) ?? null);
    setNotice(updated.sent_at ? "Comanda enviada a cocina." : "");
  }

  return <section className="orders-panel" aria-labelledby="order-visit-heading">
    <div className="orders-panel-heading">
      <div>
        <h2 id="order-visit-heading">{visit.table_name}</h2>
        <p className="orders-muted">{visit.zone_name} · {visit.people} {visit.people === 1 ? "persona" : "personas"}</p>
      </div>
      {tickets && !draft && <button className="orders-primary" type="button" disabled={saving} onClick={() => void openDraft()}>
        {saving ? "Abriendo…" : "Nueva comanda"}
      </button>}
    </div>
    <p role="status" className="orders-message">{notice}</p>
    <p role="alert" className="orders-error orders-message">{error}</p>
    {tickets === null && (error
      ? <button type="button" onClick={reloadTickets}>Reintentar</button>
      : <p role="status">Cargando comandas…</p>)}
    {tickets && (draft
      ? <div className="orders-current">
          <h3>Comanda abierta</h3>
          <p className="orders-muted">Abierta por {draft.created_by} a las <time dateTime={draft.created_at}>{timeFormat.format(new Date(draft.created_at))}</time></p>
          <OrderDraft key={draft.id} ticket={draft} token={token} tableName={visit.table_name} onReload={reloadTickets}
            onSaved={updateTicket} />
        </div>
      : sent.length === 0 && <p className="orders-muted">Aún no hay una comanda abierta para esta mesa.</p>)}
    {sent.length > 0 && <section className="orders-current" aria-labelledby="sent-orders-heading">
      <h3 id="sent-orders-heading">Enviadas a cocina</h3>
      {sent.map((ticket) => ticket.sent_at && <details key={ticket.id} className="orders-sent">
        <summary>
          <time dateTime={ticket.sent_at}>{timeFormat.format(new Date(ticket.sent_at))}</time>
          {` · ${ticket.sent_by} · ${formatMoney(ticket.total_cents)}`}
        </summary>
        <ul className="orders-rows">
          {ticket.lines.map((line) => <li className="orders-row" key={line.id}>
            <div><strong>{line.quantity} × {line.product_name}</strong>{line.note && <p className="orders-note">{line.note}</p>}</div>
            <span className="orders-amount">{formatMoney(line.price_cents * line.quantity)}</span>
          </li>)}
        </ul>
      </details>)}
    </section>}
  </section>;
}

export function OrdersPage() {
  const { token, canAccess } = useAuth();
  const guard = useContext(UnsavedChangesContext);
  const requestedVisit = useSyncExternalStore(subscribeToHash, visitFromLocation);
  const [visits, setVisits] = useState<OrderVisit[] | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const visit = requestedVisit ? visits?.find((item) => item.id === requestedVisit) : visits?.[0];

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    orderService.visits(token, controller.signal).then(
      (items) => { if (!controller.signal.aborted) setVisits(items); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, reload]);

  return <section className="orders-page" aria-labelledby="orders-heading">
    <header className="module-heading">
      <h1 id="orders-heading">Pedidos y comandas</h1>
    </header>
    <div className="orders-toolbar">
      {Boolean(visits?.length) && <label>
        Mesa en servicio
        <select value={visit?.id ?? ""} onChange={(event) => {
          if (guard?.confirmDiscard() !== false) window.location.hash = `/pedidos?visita=${event.target.value}`;
        }}>
          {!visit && <option value="" disabled>Elige otra mesa</option>}
          {visits?.map((item) => <option key={item.id} value={item.id}>{item.table_name} ({item.zone_name})</option>)}
        </select>
      </label>}
      {canAccess("salon_mesas") && <a href="#/salon" className="orders-button">Volver a Salón</a>}
    </div>
    {error && <div className="orders-panel">
      <p role="alert" className="orders-error">{error}</p>
      <button type="button" onClick={() => { setError(""); setReload((value) => value + 1); }}>Reintentar</button>
    </div>}
    {visits === null && !error && <p role="status">Cargando mesas en servicio…</p>}
    {visits?.length === 0 && <div className="orders-panel">
      <p>{canAccess("salon_mesas") ? "Abre una mesa en Salón para empezar una comanda." : "Aquí aparecerán las mesas que el personal abra en Salón."}</p>
      <div><button type="button" onClick={() => { setVisits(null); setReload((value) => value + 1); }}>Actualizar mesas</button></div>
    </div>}
    {Boolean(visits?.length) && !visit && <p className="orders-panel" role="status">La atención seleccionada ya no está activa. Elige otra mesa.</p>}
    {visit && token && <VisitTickets key={visit.id} visit={visit} token={token} />}
  </section>;
}
