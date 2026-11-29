import { useEffect, useRef, useState } from "react";
import { BillTickets } from "../components/checkout/BillTickets";
import { PaymentFacts } from "../components/checkout/PaymentFacts";
import { PaymentForm } from "../components/checkout/PaymentForm";
import { useAuth } from "../context/AuthContext";
import { checkoutService } from "../services/checkoutService";
import { diningService } from "../services/diningService";
import type { CheckoutVisit, Payment, TableBill } from "../types/checkout";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";
import "../styles/Checkout.css";

function BillPanel({ visit, token, onReleased }: {
  visit: CheckoutVisit; token: string; onReleased: (visit: CheckoutVisit) => void;
}) {
  const [bill, setBill] = useState<TableBill | null>(null);
  const [error, setError] = useState("");
  const [releasing, setReleasing] = useState(false);
  const paidHeading = useRef<HTMLHeadingElement>(null);
  const focusAfterPayment = useRef(false);
  const activeTickets = bill?.tickets.filter((ticket) => ticket.kitchen_status !== "cancelada") ?? [];
  const pending = activeTickets.filter((ticket) => ticket.kitchen_status !== "entregada").length;

  useEffect(() => {
    const controller = new AbortController();
    checkoutService.bill(token, visit.id, controller.signal).then(
      (result) => { if (!controller.signal.aborted) setBill(result); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, visit.id]);

  useEffect(() => {
    if (focusAfterPayment.current && bill?.payment) {
      paidHeading.current?.focus();
      focusAfterPayment.current = false;
    }
  }, [bill?.payment]);

  function showPayment(payment: Payment) {
    focusAfterPayment.current = true;
    setBill((current) => current && { ...current, payment });
  }

  async function release() {
    if (releasing || pending || !bill?.payment) return;
    setError("");
    setReleasing(true);
    try {
      await diningService.releaseTable(token, visit.table_id, visit.id);
      onReleased(visit);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo liberar la mesa.");
    } finally {
      setReleasing(false);
    }
  }

  return <section className="orders-panel" aria-labelledby="checkout-bill-heading">
    <header className="orders-panel-heading">
      <div>
        <h2 id="checkout-bill-heading">{bill?.payment ? "Cuenta de" : "Precuenta de"} {visit.table_name}</h2>
        <p className="orders-muted">{visit.zone_name}</p>
      </div>
      {bill && <div className="checkout-total">
        <span>{bill.payment ? "Total pagado" : "Total de la cuenta"}</span>
        <strong className="orders-amount">{formatMoney(bill.total_cents)}</strong>
      </div>}
    </header>
    <p className="orders-error orders-message" role="alert">{error}</p>
    {!bill && !error && <p role="status">Cargando precuenta…</p>}
    {bill?.has_draft_lines && <p className="checkout-attention">Hay una comanda pendiente de enviar a Cocina. Sus partidas quedan fuera de la precuenta.</p>}
    {bill?.tickets.length === 0 && <p className="orders-muted">Esta mesa todavía no tiene comandas enviadas.</p>}
    {bill && bill.tickets.length > 0 && activeTickets.length === 0 &&
      <p className="orders-muted">Las comandas enviadas se cancelaron.</p>}
    {bill && <BillTickets tickets={bill.tickets} />}
    {bill?.payment && <section className="orders-current" aria-labelledby="checkout-paid-heading">
      <h3 id="checkout-paid-heading" ref={paidHeading} tabIndex={-1}>Cobro registrado</h3>
      <PaymentFacts payment={bill.payment} />
      {pending > 0 && <p id="checkout-pending-deliveries" className="checkout-attention">
        {pending === 1 ? "Falta confirmar una entrega en Salón. " : `Falta confirmar ${pending} entregas en Salón. `}
        Después, selecciona «Actualizar cuentas».
      </p>}
      <div>
        <button type="button" className="orders-primary" disabled={releasing || pending > 0}
          aria-describedby={pending > 0 ? "checkout-pending-deliveries" : undefined} onClick={() => void release()}>
          {releasing ? "Liberando mesa…" : "Liberar mesa"}
        </button>
      </div>
    </section>}
    {bill && activeTickets.length > 0 && !bill.has_draft_lines && !bill.payment &&
      <PaymentForm token={token} visitId={visit.id} version={bill.version} total={bill.total_cents}
        onPaid={showPayment} />}
  </section>;
}

export function CheckoutPage() {
  const { token } = useAuth();
  const [selectedId, setSelectedId] = useState(() =>
    new URLSearchParams(window.location.hash.split("?")[1]).get("visita") ?? "");
  const [visits, setVisits] = useState<CheckoutVisit[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reload, setReload] = useState(0);
  const visit = selectedId ? visits?.find((item) => item.id === selectedId) : visits?.[0];

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    checkoutService.visits(token, controller.signal).then(
      (items) => { if (!controller.signal.aborted) setVisits(items); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, reload]);

  function refresh() {
    setError("");
    setVisits(null);
    setReload((value) => value + 1);
  }

  function released(closed: CheckoutVisit) {
    setNotice(`${closed.table_name} quedó libre.`);
    setSelectedId((current) => current === closed.id ? "" : current);
    refresh();
  }

  return <section className="orders-page checkout-page" aria-labelledby="checkout-heading">
    <header className="module-heading"><h1 id="checkout-heading">Caja y cobro</h1></header>
    <div className="orders-toolbar">
      <label>
        Mesa
        <select value={visit?.id ?? ""} disabled={!visits?.length} onChange={(event) => {
          setSelectedId(event.target.value);
          setNotice("");
        }}>
          {!visit && <option value="" disabled>Selecciona una mesa</option>}
          {visits?.map((item) => <option value={item.id} key={item.id}>{item.zone_name} / {item.table_name}</option>)}
        </select>
      </label>
      <button type="button" onClick={refresh} disabled={!visits && !error}>Actualizar cuentas</button>
    </div>
    <p className="orders-message" role="status">{notice}</p>
    <p className="orders-error orders-message" role="alert">{error}</p>
    {!visits && !error && <p role="status">Cargando mesas ocupadas…</p>}
    {visits?.length === 0 && <p className="orders-panel">No hay mesas ocupadas.</p>}
    {visits && visits.length > 0 && !visit && <p className="orders-panel">La atención solicitada ya no está abierta. Selecciona una mesa.</p>}
    {visit && token && <BillPanel key={visit.id} visit={visit} token={token} onReleased={released} />}
  </section>;
}
