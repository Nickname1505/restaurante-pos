import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "../../services/api";
import { checkoutService } from "../../services/checkoutService";
import { paymentMethodLabels, type Payment, type PaymentMethod, type PaymentRequest } from "../../types/checkout";
import { formatMoney } from "../../utils/money";

const methods = Object.keys(paymentMethodLabels) as PaymentMethod[];

function parseCash(value: string) {
  const amount = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(value.trim());
  if (!amount) return null;
  const cents = Number(amount[1]) * 100 + Number((amount[2] ?? "").padEnd(2, "0"));
  return Number.isSafeInteger(cents) ? cents : null;
}

export function PaymentForm({ token, visitId, version, total, onPaid }: {
  token: string;
  visitId: string;
  version: string;
  total: number;
  onPaid: (payment: Payment) => void;
}) {
  const [method, setMethod] = useState<PaymentMethod | "">("");
  const [cash, setCash] = useState("");
  const [busy, setBusy] = useState(false);
  const [stale, setStale] = useState(false);
  const [error, setError] = useState("");
  const cashField = useRef<HTMLInputElement>(null);
  const attempt = useRef<PaymentRequest | null>(null);
  const received = method === "efectivo" ? parseCash(cash) : null;
  const change = received !== null && received >= total ? received - total : null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || stale || !method) return;
    if (method === "efectivo" && change === null) {
      cashField.current?.setCustomValidity(received === null
        ? "Ingresa el importe con hasta dos decimales."
        : "El efectivo recibido debe cubrir el total de la cuenta.");
      cashField.current?.reportValidity();
      return;
    }

    const previous = attempt.current;
    const payment = previous?.method === method && previous.received_cents === received
      ? previous
      : { request_id: crypto.randomUUID(), bill_version: version, method, received_cents: received };
    attempt.current = payment;
    setError("");
    setBusy(true);
    try {
      onPaid(await checkoutService.pay(token, visitId, payment));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo registrar el cobro.");
      if (cause instanceof ApiError && cause.status === 409) setStale(true);
    } finally {
      setBusy(false);
    }
  }

  return <form className="checkout-payment orders-current" aria-labelledby="checkout-payment-heading"
    method="post" action={`/api/checkout/visits/${visitId}/payment`} onSubmit={(event) => void submit(event)}>
    <h3 id="checkout-payment-heading">Registrar cobro</h3>
    <fieldset className="checkout-methods" disabled={busy || stale}>
      <legend>Método de pago</legend>
      <div>{methods.map((option) => <label key={option}>
        <input name="method" type="radio" value={option} required checked={method === option} onChange={() => setMethod(option)} />
        {paymentMethodLabels[option]}
      </label>)}</div>
    </fieldset>
    {method === "efectivo" && <div className="checkout-cash">
      <label>
        Efectivo recibido (MXN)
        <input ref={cashField} type="text" inputMode="decimal" name="received" required value={cash}
          disabled={busy || stale} maxLength={18} onChange={(event) => {
            event.target.setCustomValidity("");
            setCash(event.target.value);
          }} />
      </label>
      <p>Cambio <output className="orders-amount">{change === null ? "—" : formatMoney(change)}</output></p>
    </div>}
    <p className="orders-error orders-message" role="alert">{error}</p>
    {stale && <p className="orders-muted">Selecciona «Actualizar cuentas» antes de continuar.</p>}
    <button type="submit" className="orders-primary" disabled={busy || stale}>
      {busy ? "Registrando cobro…" : `Registrar cobro de ${formatMoney(total)}`}
    </button>
  </form>;
}
