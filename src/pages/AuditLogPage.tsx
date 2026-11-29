import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { orderService } from "../services/orderService";
import type { OrderCancellation } from "../types/orders";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";

const dateFormat = new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" });

export function AuditLogPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<OrderCancellation[] | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    orderService.cancellations(token, controller.signal).then(
      (result) => { if (!controller.signal.aborted) setItems(result); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, reload]);

  function refresh() {
    setError("");
    setItems(null);
    setReload((value) => value + 1);
  }

  return <section className="orders-page" aria-labelledby="order-cancellation-page">
    <header className="module-heading orders-panel-heading">
      <div>
        <h1 id="order-cancellation-page">Cancelaciones y mermas</h1>
        <p>Últimas 50 cancelaciones autorizadas</p>
      </div>
      <button type="button" onClick={refresh} disabled={!items && !error}>{error ? "Reintentar" : "Actualizar"}</button>
    </header>
    <p role="alert" className="orders-error orders-message">{error}</p>
    {!items && !error && <p role="status">Cargando cancelaciones…</p>}
    {items?.length === 0 && <p className="orders-panel">Aún no hay cancelaciones registradas.</p>}
    {items && items.length > 0 && <div className="orders-panel">
      <ol className="orders-cancellations" role="list">
        {items.map((event) => <li key={`${event.ticket_id}:${event.id}`}>
          <div className="orders-panel-heading">
            <div>
              <h2>{event.table_name}</h2>
              <p className="orders-muted">{event.zone_name}</p>
            </div>
            <time className="orders-muted" dateTime={event.created_at}>{dateFormat.format(new Date(event.created_at))}</time>
          </div>
          <p><strong>{event.reason}</strong></p>
          <ul>{event.items.map((item) => <li key={item.id}>{item.quantity} × {item.product_name}</li>)}</ul>
          <dl className="orders-cancellation-facts">
            <div><dt>Solicitó</dt><dd>{event.requested_by}</dd></div>
            <div><dt>Autorizó</dt><dd>{event.authorized_by}</dd></div>
            <div><dt>Merma</dt><dd>{event.waste ? "Sí" : "No"}</dd></div>
            <div><dt>Importe descontado</dt><dd className="orders-amount">{formatMoney(event.amount_cents)}</dd></div>
          </dl>
        </li>)}
      </ol>
    </div>}
  </section>;
}
