import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "../../services/api";
import { orderService } from "../../services/orderService";
import type { OrderLine, OrderTicket } from "../../types/orders";
import { formatMoney } from "../../utils/money";

export function CancelOrderDialog({ ticket, line, tableName, token, onDismiss, onSaved, onReload }: {
  ticket: OrderTicket;
  line: OrderLine | null;
  tableName: string;
  token: string;
  onDismiss: () => void;
  onSaved: (ticket: OrderTicket) => void;
  onReload: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const pinField = useRef<HTMLInputElement>(null);
  const attempt = useRef<{ id: string; reason: string; waste: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [stale, setStale] = useState(false);
  const [error, setError] = useState("");
  const amount = line ? line.price_cents * line.quantity : ticket.total_cents;

  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || stale || !pinField.current) return;
    const fields = new FormData(event.currentTarget);
    const reason = String(fields.get("reason") ?? "").trim();
    const reasonField = event.currentTarget.elements.namedItem("reason") as HTMLTextAreaElement;
    if (!reason) {
      reasonField.setCustomValidity("Escribe el motivo de la cancelación.");
      reasonField.reportValidity();
      return;
    }
    const waste = fields.get("waste") === "yes";
    const pin = pinField.current.value;
    pinField.current.value = "";
    const previous = attempt.current;
    const id = previous?.reason === reason && previous.waste === waste ? previous.id : crypto.randomUUID();
    attempt.current = { id, reason, waste };
    setError("");
    setBusy(true);
    try {
      const updated = await orderService.cancel(token, ticket.id, {
        revision: ticket.revision, request_id: id, line_id: line?.id ?? null, reason, waste, pin,
      });
      if (!updated || updated.id !== ticket.id) {
        setError("Falta confirmar el resultado. Reintenta esta cancelación con los mismos datos o vuelve a consultar la comanda.");
        return;
      }
      dialog.current?.close();
      onSaved(updated);
    } catch (cause) {
      if (cause instanceof ApiError) {
        if (cause.status === 409) setStale(true);
        if (cause.status === 0 || cause.status >= 500) {
          setError("Falta confirmar el resultado. Reintenta esta cancelación con los mismos datos o vuelve a consultar la comanda.");
          return;
        }
        if (cause.status === 429 && cause.retryAfterSeconds > 0) {
          setError(`Espera ${cause.retryAfterSeconds} segundos antes de intentar autorizar otra vez.`);
          return;
        }
        if (cause.status === 403) pinField.current?.focus();
      }
      setError(cause instanceof Error ? cause.message : "No se pudo confirmar la cancelación.");
    } finally {
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="orders-dialog" aria-labelledby="cancel-order-heading"
    aria-describedby="cancel-order-summary" onClose={onDismiss} onCancel={(event) => { if (busy) event.preventDefault(); }}>
    <h3 id="cancel-order-heading">{line ? "Cancelar partida" : "Cancelar comanda"}</h3>
    <p id="cancel-order-summary">{tableName} · {line ? `${line.quantity} × ${line.product_name}` : "Toda la comanda"} · Descuento de {formatMoney(amount)}</p>
    <form className="orders-cancellation-form" method="post" action={`/api/orders/tickets/${ticket.id}/cancel`}
      onSubmit={(event) => void submit(event)}>
      <label>
        Motivo
        <textarea name="reason" rows={3} required maxLength={240} readOnly={busy || stale}
          onChange={(event) => event.currentTarget.setCustomValidity("")} />
      </label>
      <fieldset className="orders-cancellation-waste" disabled={busy || stale}>
        <legend>¿Hubo merma?</legend>
        <div>
          <label><input type="radio" name="waste" value="yes" required /> Sí</label>
          <label><input type="radio" name="waste" value="no" required /> No</label>
        </div>
      </fieldset>
      <label>
        PIN de administrador o cajero
        <input ref={pinField} type="password" name="pin" inputMode="numeric" autoComplete="off" required
          minLength={6} maxLength={6} pattern="[0-9]{6}" readOnly={busy} disabled={stale} />
      </label>
      <p className="orders-error orders-message" role="alert">{error}</p>
      <div className="orders-actions">
        <button type="button" autoFocus disabled={busy} onClick={() => dialog.current?.close()}>Volver</button>
        {stale
          ? <button type="button" onClick={() => { dialog.current?.close(); onReload(); }}>Actualizar comandas</button>
          : <button type="submit" className="orders-danger" disabled={busy}>
            {busy ? "Autorizando…" : "Autorizar cancelación"}
          </button>}
      </div>
    </form>
  </dialog>;
}
