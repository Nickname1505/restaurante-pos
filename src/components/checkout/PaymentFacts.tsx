import { paymentMethodLabels, type Payment } from "../../types/checkout";
import { formatMoney } from "../../utils/money";

const dateFormat = new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" });

export function PaymentDate({ value }: { value: string }) {
  return <time dateTime={value}>{dateFormat.format(new Date(value))}</time>;
}

export function PaymentFacts({ payment }: { payment: Payment }) {
  return <dl className="checkout-facts">
    <div><dt>Método</dt><dd>{paymentMethodLabels[payment.method]}</dd></div>
    <div><dt>Registró el cobro</dt><dd>{payment.paid_by}</dd></div>
    <div><dt>Fecha y hora</dt><dd><PaymentDate value={payment.paid_at} /></dd></div>
    {payment.received_cents !== null && payment.change_cents !== null && <>
      <div><dt>Efectivo recibido</dt><dd className="orders-amount">{formatMoney(payment.received_cents)}</dd></div>
      <div><dt>Cambio</dt><dd className="orders-amount">{formatMoney(payment.change_cents)}</dd></div>
    </>}
  </dl>;
}
