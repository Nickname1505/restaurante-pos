import { useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { CancelOrderDialog } from "../components/orders/CancelOrderDialog";
import { OrderDraft } from "../components/orders/OrderDraft";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { orderService } from "../services/orderService";
import type { OrderLine, OrderTicket, OrderVisit } from "../types/orders";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";

const timeFormat = new Intl.DateTimeFormat("es-MX", { hour: "numeric", minute: "2-digit" });
const POLL_INTERVAL_MS = 5_000;

type VisitList = {
  visits: OrderVisit[];
  defaultVisitId: string;
  lastSelected?: OrderVisit;
};

function visitFromLocation() {
  return new URLSearchParams(window.location.hash.split("?")[1]).get("visita") ?? "";
}

function subscribeToHash(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

function VisitTickets({ visit, token, closed }: { visit: OrderVisit; token: string; closed: boolean }) {
  const [tickets, setTickets] = useState<OrderTicket[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [reload, setReload] = useState(0);
  const [cancellation, setCancellation] = useState<{ ticket: OrderTicket; line: OrderLine | null } | null>(null);
  const sentHeading = useRef<HTMLHeadingElement>(null);
  const draft = tickets?.find((ticket) => !ticket.sent_at);
  const sent = tickets?.filter((ticket) => ticket.sent_at).reverse() ?? [];
  const readOnly = closed || Boolean(visit.is_paid);

  useEffect(() => {
    if (closed) return;
    const controller = new AbortController();
    orderService.tickets(token, visit.id, controller.signal).then(
      (items) => {
        if (!controller.signal.aborted) {
          setTickets((current) => {
            const openDraft = current?.find((item) => !item.sent_at);
            return openDraft ? [openDraft, ...items.filter((item) => item.sent_at && item.id !== openDraft.id)] : items;
          });
        }
      },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, visit.id, reload, closed]);

  async function openDraft() {
    if (saving || readOnly) return;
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

  function showCancellation(updated: OrderTicket) {
    setTickets((current) => current?.map((item) => item.id === updated.id ? updated : item) ?? null);
    setNotice(updated.cancelled_at ? "Comanda cancelada." : "Partida cancelada. El total se actualizó.");
    requestAnimationFrame(() => {
      if (document.activeElement === document.body) sentHeading.current?.focus();
    });
  }

  return <section className="orders-panel" aria-labelledby="order-visit-heading">
    <div className="orders-panel-heading">
      <div>
        <h2 id="order-visit-heading">{visit.table_name}</h2>
        <p className="orders-muted">{visit.zone_name} · {visit.people} {visit.people === 1 ? "persona" : "personas"}</p>
      </div>
      {tickets && !draft && !readOnly && <button className="orders-primary" type="button" disabled={saving} onClick={() => void openDraft()}>
        {saving ? "Abriendo…" : "Nueva comanda"}
      </button>}
    </div>
    {!closed && visit.is_paid && <p className="orders-muted">La cuenta está liquidada. Puedes consultar sus comandas.</p>}
    <p role="status" className="orders-message">{!closed && notice}</p>
    <p role="alert" className="orders-error orders-message">{error}</p>
    {!closed && tickets === null && (error
      ? <button type="button" onClick={reloadTickets}>Reintentar</button>
      : <p role="status">Cargando comandas…</p>)}
    {tickets && (draft
      ? <div className="orders-current">
          <h3>{closed ? "Borrador de la atención cerrada" : "Comanda abierta"}</h3>
          <p className="orders-muted">Abierta por {draft.created_by} a las <time dateTime={draft.created_at}>{timeFormat.format(new Date(draft.created_at))}</time></p>
          <OrderDraft key={draft.id} ticket={draft} token={token} tableName={visit.table_name} readOnly={readOnly}
            onReload={reloadTickets} onSaved={updateTicket} />
        </div>
      : sent.length === 0 && <p className="orders-muted">Aún no hay una comanda abierta para esta mesa.</p>)}
    {sent.length > 0 && <section className="orders-current" aria-labelledby="sent-orders-heading">
      <h3 id="sent-orders-heading" ref={sentHeading} tabIndex={-1}>Enviadas a cocina</h3>
      {sent.map((ticket) => ticket.sent_at && <details key={ticket.id} className="orders-sent">
        <summary>
          <time dateTime={ticket.sent_at}>{timeFormat.format(new Date(ticket.sent_at))}</time>
          {` · ${ticket.sent_by} · ${formatMoney(ticket.total_cents)}`}
          {ticket.cancelled_at && " · Cancelada"}
        </summary>
        <ul className="orders-rows">
          {ticket.lines.map((line) => <li className="orders-row" key={line.id}>
            <div>
              <strong className={line.cancelled ? "orders-cancelled-item" : undefined}>{line.quantity} × {line.product_name}</strong>
              {line.note && <p className="orders-note">{line.note}</p>}
            </div>
            {line.cancelled
              ? <span className="orders-error">Cancelada</span>
              : <>
                  <span className="orders-amount">{formatMoney(line.price_cents * line.quantity)}</span>
                  {!readOnly && <button type="button" className="orders-danger"
                    aria-label={`Cancelar partida de ${line.product_name}`}
                    onClick={() => setCancellation({ ticket, line })}>Cancelar partida</button>}
                </>}
          </li>)}
        </ul>
        {!ticket.cancelled_at && !readOnly && <button type="button" className="orders-danger"
          onClick={() => setCancellation({ ticket, line: null })}>Cancelar comanda</button>}
      </details>)}
    </section>}
    {cancellation && !readOnly && <CancelOrderDialog {...cancellation} tableName={visit.table_name} token={token}
      onDismiss={() => setCancellation(null)} onSaved={showCancellation} onReload={() => setReload((value) => value + 1)} />}
  </section>;
}

export function OrdersPage() {
  const { token, canAccess } = useAuth();
  const guard = useContext(UnsavedChangesContext);
  const requestedVisit = useSyncExternalStore(subscribeToHash, visitFromLocation);
  const [visitList, setVisitList] = useState<VisitList | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const visits = visitList?.visits;
  const selectedId = requestedVisit || visitList?.defaultVisitId || "";
  const activeVisit = visits?.find((item) => item.id === selectedId);
  const lastSelected = visitList?.lastSelected;
  const visit = activeVisit ?? (lastSelected?.id === selectedId ? lastSelected : undefined);
  const closed = Boolean(visits && selectedId && !activeVisit);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: number | undefined;

    async function readVisits(activeToken: string) {
      try {
        const items = await orderService.visits(activeToken, controller.signal);
        if (controller.signal.aborted) return;
        if (!Array.isArray(items)) throw new Error("El servidor no devolvió la lista de mesas.");
        setVisitList((current) => {
          const defaultVisitId = current?.defaultVisitId || items[0]?.id || "";
          const id = requestedVisit || defaultVisitId;
          const selected = items.find((item) => item.id === id) ?? current?.visits.find((item) => item.id === id);
          return { visits: items, defaultVisitId, lastSelected: selected ?? current?.lastSelected };
        });
        setError("");
      } catch (cause) {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : "No se pudieron actualizar las mesas.");
        }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(() => void readVisits(activeToken), POLL_INTERVAL_MS);
      }
    }

    void readVisits(token);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [token, reload, requestedVisit]);

  return <section className="orders-page" aria-labelledby="orders-heading">
    <header className="module-heading">
      <h1 id="orders-heading">Pedidos y comandas</h1>
    </header>
    <div className="orders-toolbar">
      {Boolean(visits?.length) && <label>
        Mesa en servicio
        <select value={activeVisit?.id ?? ""} aria-describedby={closed ? "orders-visit-status" : undefined} onChange={(event) => {
          if (guard?.confirmDiscard() !== false) window.location.hash = `/pedidos?visita=${event.target.value}`;
        }}>
          {!activeVisit && <option value="" disabled>Elige otra mesa</option>}
          {visits?.map((item) => <option key={item.id} value={item.id}>{item.table_name} ({item.zone_name})</option>)}
        </select>
      </label>}
      <button type="button" onClick={() => setReload((value) => value + 1)}>Actualizar mesas</button>
      {canAccess("salon_mesas") && <a href="#/salon" className="orders-button">Volver a Salón</a>}
    </div>
    {error && <div className="orders-panel">
      <p role="alert" className="orders-error">
        {visits && "Se muestran las últimas mesas recibidas. "}{error}
      </p>
    </div>}
    {!visits && !error && <p>Cargando mesas en servicio…</p>}
    {visits?.length === 0 && !closed && <div className="orders-panel">
      <p>{canAccess("salon_mesas") ? "Abre una mesa en Salón para empezar una comanda." : "Aquí aparecerán las mesas que el personal abra en Salón."}</p>
    </div>}
    <p id="orders-visit-status" className={closed ? "orders-panel" : "orders-message"} role="status">
      {closed && <>
        {visit ? `La atención de ${visit.table_name} se cerró. ` : "La atención seleccionada ya no está activa. "}
        {visits?.length ? "Elige otra mesa para continuar." : "Las nuevas atenciones aparecerán aquí."}
      </>}
    </p>
    {visit && token && <VisitTickets key={visit.id} visit={visit} token={token} closed={closed} />}
  </section>;
}
