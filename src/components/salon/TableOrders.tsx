import { useEffect, useRef, useState } from "react";
import { orderService } from "../../services/orderService";
import { kitchenStatusLabels, type SalonTicket } from "../../types/orders";

const statusTime = new Intl.DateTimeFormat("es-MX", { timeStyle: "medium" });

export function TableOrders({ token, tickets, disabled, refresh }: {
  token: string;
  tickets: SalonTicket[];
  disabled: boolean;
  refresh: () => void;
}) {
  const [delivering, setDelivering] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const focusAfterDelivery = useRef<string | null>(null);
  const busy = disabled || delivering !== null;

  useEffect(() => {
    const ticketId = focusAfterDelivery.current;
    if (!ticketId || tickets.some((ticket) => ticket.id === ticketId && ticket.kitchen_status === "lista")) return;
    if (document.activeElement === document.body) heading.current?.focus();
    focusAfterDelivery.current = null;
  }, [tickets, notice]);

  async function confirmDelivery(ticketId: string, button: HTMLButtonElement) {
    if (busy) return;
    const hadFocus = document.activeElement === button;
    setDelivering(ticketId);
    setNotice("");
    setError("");
    try {
      await orderService.deliverTicket(token, ticketId);
      if (hadFocus && (document.activeElement === button || document.activeElement === document.body)) {
        focusAfterDelivery.current = ticketId;
      }
      setNotice("Entrega confirmada.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo confirmar la entrega.");
    } finally {
      refresh();
      setDelivering(null);
    }
  }

  return <section className="salon-table-orders" aria-labelledby="salon-table-orders-heading">
    <h3 id="salon-table-orders-heading" ref={heading} tabIndex={-1}>Comandas de la mesa</h3>
    <p className="salon-delivery-message" role="status">{notice}</p>
    <p className="salon-delivery-message salon-action-error" role="alert">{error}</p>
    {tickets.length === 0 ? <p className="salon-muted">Los estados aparecen al enviar una comanda a cocina.</p> : <ol className="salon-order-list">
      {tickets.map((ticket) => <li key={ticket.id} className="salon-order-ticket" data-kitchen-status={ticket.kitchen_status}>
        <div className="salon-order-state" id={`salon-order-state-${ticket.id}`}>
          <span className="salon-order-status">{kitchenStatusLabels[ticket.kitchen_status]}</span>
          <time className="salon-muted" dateTime={ticket.status_at}>{statusTime.format(new Date(ticket.status_at))}</time>
        </div>
        <ul className="salon-order-lines">
          {ticket.lines.map((line) => <li key={line.id}>
            <strong className={line.cancelled ? "salon-cancelled-item" : undefined}>{line.quantity} × {line.product_name}</strong>
            {line.cancelled && <p className="salon-muted">Partida cancelada</p>}
            {line.note && <p className="salon-muted salon-order-note">{line.note}</p>}
          </li>)}
        </ul>
        {ticket.kitchen_status === "lista" && <button type="button" className="salon-button salon-delivery-button" aria-disabled={busy}
          aria-describedby={`salon-order-state-${ticket.id}`}
          onClick={(event) => void confirmDelivery(ticket.id, event.currentTarget)}>
          {delivering === ticket.id ? "Confirmando…" : "Confirmar entrega"}
        </button>}
      </li>)}
    </ol>}
  </section>;
}
