import { useId } from "react";
import type { BillTicket } from "../../types/checkout";
import { kitchenStatusLabels } from "../../types/orders";
import { formatMoney } from "../../utils/money";

const timeFormat = new Intl.DateTimeFormat("es-MX", { hour: "numeric", minute: "2-digit" });

export function BillTickets({ tickets }: { tickets: BillTicket[] }) {
  const id = useId();
  return tickets.map((ticket, index) => (
    <section className="checkout-ticket" key={ticket.id} aria-labelledby={`${id}-${index}`}>
      <div className="orders-panel-heading">
        <h3 id={`${id}-${index}`}>Comanda {index + 1}</h3>
        <p className="orders-muted">
          <time dateTime={ticket.sent_at}>{timeFormat.format(new Date(ticket.sent_at))}</time>
          {" · "}{kitchenStatusLabels[ticket.kitchen_status]}
        </p>
      </div>
      <div className="checkout-table" role="region" aria-labelledby={`${id}-${index}`} tabIndex={0}>
        <table aria-labelledby={`${id}-${index}`}>
          <thead><tr>
            <th scope="col">Producto</th>
            <th scope="col">Cantidad</th>
            <th scope="col">Precio unitario</th>
            <th scope="col">Importe</th>
          </tr></thead>
          <tbody>{ticket.lines.map((line) => <tr key={line.id}>
            <th scope="row">
              <span className={line.cancelled ? "orders-cancelled-item" : undefined}>{line.product_name}</span>
              {line.cancelled && <small className="orders-error">Cancelada</small>}
              {line.note && <small className="orders-note">{line.note}</small>}
            </th>
            <td>{line.quantity}</td>
            <td>{formatMoney(line.price_cents)}</td>
            <td>{formatMoney(line.cancelled ? 0 : line.price_cents * line.quantity)}</td>
          </tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={3}>Subtotal</th><td>{formatMoney(ticket.total_cents)}</td></tr></tfoot>
        </table>
      </div>
    </section>
  ));
}
