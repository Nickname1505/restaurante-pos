import { useContext, useEffect, useRef, useState, type FormEvent } from "react";
import { UnsavedChangesContext } from "../../context/UnsavedChangesContext";
import { ApiError } from "../../services/api";
import { orderService } from "../../services/orderService";
import type { Product } from "../../services/productService";
import type { OrderLine, OrderTicket } from "../../types/orders";
import { formatMoney } from "../../utils/money";

type EditableLine = Omit<OrderLine, "quantity" | "cancelled"> & { quantity: string };

function editable(lines: OrderLine[]): EditableLine[] {
  return lines.map((line) => ({ ...line, quantity: String(line.quantity) }));
}

function searchText(text: string) {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("es-MX");
}

export function OrderDraft({ token, ticket, tableName, readOnly, onSaved, onReload }: {
  token: string;
  ticket: OrderTicket;
  tableName: string;
  readOnly: boolean;
  onSaved: (ticket: OrderTicket) => void;
  onReload: () => void;
}) {
  const guard = useContext(UnsavedChangesContext);
  const reportChanges = guard?.report;
  const confirmation = useRef<HTMLDialogElement>(null);
  const [lines, setLines] = useState(() => editable(ticket.lines));
  const [products, setProducts] = useState<Product[] | null>(null);
  const [filter, setFilter] = useState("");
  const [catalogError, setCatalogError] = useState("");
  const [catalogReload, setCatalogReload] = useState(0);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const dirty = lines.length !== ticket.lines.length || lines.some((line, index) => {
    const saved = ticket.lines[index];
    return line.id !== saved.id || line.quantity !== String(saved.quantity) || line.note !== saved.note;
  });
  const query = searchText(filter.trim());
  const matches = products?.filter((product) => searchText(`${product.name} ${product.category}`).includes(query));
  const total = lines.reduce((sum, line) => sum + line.price_cents * Number(line.quantity), 0);

  useEffect(() => {
    if (readOnly) return;
    const controller = new AbortController();
    orderService.products(token, controller.signal).then(
      (items) => { if (!controller.signal.aborted) setProducts(items); },
      (cause: Error) => { if (!controller.signal.aborted) setCatalogError(cause.message); },
    );
    return () => controller.abort();
  }, [token, catalogReload, readOnly]);

  useEffect(() => {
    if (readOnly) confirmation.current?.close();
  }, [readOnly]);

  useEffect(() => {
    reportChanges?.(dirty || saving);
    return () => reportChanges?.(false);
  }, [dirty, saving, reportChanges]);

  function addProduct(product: Product) {
    const line: EditableLine = { id: crypto.randomUUID(), product_id: product.id, product_name: product.name,
      price_cents: product.price_cents, quantity: "1", note: "" };
    setLines((current) => [...current, line]);
    setNotice(`«${product.name}» agregado a la comanda.`);
  }

  function editLine(id: string, change: Partial<Pick<EditableLine, "quantity" | "note">>) {
    setLines((current) => current.map((line) => line.id === id ? { ...line, ...change } : line));
    setNotice("");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (readOnly) return;
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    if (submitter?.value === "send") confirmation.current?.showModal();
    else void save(false);
  }

  async function save(dispatch: boolean) {
    if (readOnly || (!dirty && !dispatch) || saving) return;
    setSaving(true);
    setNotice("");
    setError("");
    setConflict(false);
    try {
      let current = ticket;
      if (dirty) {
        current = await orderService.saveDraft(token, ticket.id, ticket.revision,
          lines.map(({ id, product_id, quantity, note }) => ({ id, product_id, quantity: Number(quantity), note })));
        onSaved(current);
        setLines(editable(current.lines));
        if (dispatch && current.lines.some((line, index) =>
          line.price_cents !== lines[index].price_cents || line.product_name !== lines[index].product_name,
        )) {
          setNotice("El catálogo cambió. Revisa las partidas y confirma el envío de nuevo.");
          return;
        }
      }
      if (dispatch) onSaved(await orderService.sendTicket(token, current.id, current.revision));
      else setNotice("Comanda guardada.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la comanda.");
      if (cause instanceof ApiError && cause.status === 409) setConflict(true);
      if (cause instanceof ApiError && cause.status === 404) setCatalogReload((value) => value + 1);
    } finally {
      setSaving(false);
    }
  }

  return <div className="orders-capture" data-read-only={readOnly}>
    {!readOnly && <section className="orders-catalog" aria-labelledby="order-catalog-heading">
      <h4 id="order-catalog-heading">Agregar productos</h4>
      <search><label>Buscar por nombre o categoría<input type="search" value={filter}
        onChange={(event) => setFilter(event.target.value)} /></label></search>
      {catalogError && <>
        <p className="orders-error" role="alert">{catalogError}</p>
        <button type="button" onClick={() => { setCatalogError(""); setCatalogReload((value) => value + 1); }}>Reintentar catálogo</button>
      </>}
      {!products && !catalogError && <p role="status">Cargando catálogo…</p>}
      {matches && (matches.length === 0 ? <p className="orders-muted">
        {query ? "No se encontraron productos." : "El catálogo no tiene productos disponibles."}
      </p> : <ul className="orders-rows">
        {matches.map((product) => <li className="orders-row" key={product.id}>
          <div><strong>{product.name}</strong><p className="orders-muted">{product.category}</p></div>
          <span className="orders-amount">{formatMoney(product.price_cents)}</span>
          <button type="button" disabled={saving || lines.length >= 100} aria-label={`Agregar ${product.name}`} onClick={() => addProduct(product)}>Agregar</button>
        </li>)}
      </ul>)}
    </section>}

    <form className="orders-receipt" aria-labelledby="order-lines-heading" onSubmit={submit}>
      <h4 id="order-lines-heading">Partidas</h4>
      {readOnly && <p className="orders-muted">
        {dirty ? "Los cambios locales siguen visibles para consulta." : "Comanda de solo lectura."}
      </p>}
      <fieldset disabled={saving}>
        {lines.length === 0 ? <p className="orders-muted">Agrega platillos para empezar la comanda.</p> :
          <ul className="orders-rows">
            {lines.map((line) => <li className="orders-line" key={line.id}>
              <div className="orders-panel-heading">
                <strong>{line.product_name}</strong><span className="orders-amount">{formatMoney(line.price_cents * Number(line.quantity))}</span>
              </div>
              <div className="orders-line-controls">
                <label>Cantidad<input type="number" min={1} max={99} step={1} required
                  name={`quantity-${line.id}`} aria-label={`Cantidad de ${line.product_name}`} value={line.quantity} readOnly={readOnly}
                  onChange={(event) => editLine(line.id, { quantity: event.target.value })} /></label>
                <label>Nota para cocina<textarea rows={2} maxLength={240} name={`note-${line.id}`}
                  aria-label={`Nota para cocina de ${line.product_name}`} value={line.note} readOnly={readOnly}
                  onChange={(event) => editLine(line.id, { note: event.target.value })} /></label>
              </div>
              {!readOnly && <button type="button" aria-label={`Quitar ${line.product_name}`}
                onClick={() => { setLines((current) => current.filter((item) => item.id !== line.id)); setNotice(`«${line.product_name}» quitado.`); }}>Quitar</button>}
            </li>)}
          </ul>}
        <div className="orders-total"><span>Total</span><strong className="orders-amount">{formatMoney(total)}</strong></div>
        <p className="orders-message" role="status">{notice}</p>
        <p className="orders-error orders-message" role="alert">{error}</p>
        {!readOnly && <div className="orders-actions">
          {conflict && <button type="button" onClick={() => { if (guard?.confirmDiscard() !== false) onReload(); }}>Recargar comanda</button>}
          <button type="submit" disabled={!dirty}>Guardar comanda</button>
          <button className="orders-primary" type="submit" value="send" disabled={lines.length === 0}>Enviar a cocina</button>
        </div>}
        {saving && <p role="status" className="orders-muted">Procesando la comanda…</p>}
      </fieldset>
    </form>
    <dialog className="orders-dialog" ref={confirmation} aria-labelledby="send-ticket-title" aria-describedby="send-ticket-description"
      onClose={(event) => {
        const confirmed = event.currentTarget.returnValue === "send";
        event.currentTarget.returnValue = "";
        if (confirmed) void save(true);
      }}>
      <h3 id="send-ticket-title">¿Enviar la comanda a cocina?</h3>
      <p id="send-ticket-description">{tableName} · {lines.length} {lines.length === 1 ? "partida" : "partidas"} · {formatMoney(total)}</p>
      <form method="dialog" className="orders-actions">
        <button type="submit" value="cancel" autoFocus>Cancelar</button>
        <button className="orders-primary" type="submit" value="send">Confirmar envío</button>
      </form>
    </dialog>
  </div>;
}
