import { useEffect, useRef, useState } from "react";
import { BillTickets } from "../components/checkout/BillTickets";
import { PaymentDate, PaymentFacts } from "../components/checkout/PaymentFacts";
import { useAuth } from "../context/AuthContext";
import { checkoutService } from "../services/checkoutService";
import { paymentMethodLabels, type SaleDetail, type SalePage } from "../types/checkout";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";
import "../styles/Checkout.css";

function SaleList({ token, page, onPage, onOpen }: {
  token: string; page: number; onPage: (value: number) => void; onOpen: (visitId: string) => void;
}) {
  const [result, setResult] = useState<SalePage | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    checkoutService.sales(token, page, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResult(data); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, page, reload]);

  function refresh() {
    setResult(null);
    setError("");
    setReload((value) => value + 1);
  }

  return <section className="orders-panel" aria-labelledby="sales-list-heading">
    <div className="orders-panel-heading">
      <h2 id="sales-list-heading">Ventas registradas</h2>
      <button type="button" disabled={!result && !error} onClick={refresh}>Actualizar ventas</button>
    </div>
    <p role="alert" className="orders-error orders-message">{error}</p>
    {!result && !error && <p role="status">Cargando ventas…</p>}
    {result?.sales.length === 0 && <p className="orders-muted">No hay ventas registradas.</p>}
    {result && result.sales.length > 0 && <div className="checkout-table" role="region" aria-labelledby="sales-list-heading" tabIndex={0}>
      <table aria-labelledby="sales-list-heading">
        <thead><tr>
          <th scope="col">Mesa</th>
          <th scope="col">Fecha y hora</th>
          <th scope="col">Método</th>
          <th scope="col">Registró el cobro</th>
          <th scope="col">Total</th>
        </tr></thead>
        <tbody>{result.sales.map((sale) => <tr key={sale.visit_id}>
          <th scope="row">
            <button type="button" className="checkout-sale-link" onClick={() => onOpen(sale.visit_id)}
              aria-label={`Ver venta de ${sale.table_name}`}>
              {sale.table_name}
            </button>
            <small className="orders-muted">{sale.zone_name}</small>
          </th>
          <td><PaymentDate value={sale.paid_at} /></td>
          <td>{paymentMethodLabels[sale.method]}</td>
          <td>{sale.paid_by}</td>
          <td className="orders-amount">{formatMoney(sale.total_cents)}</td>
        </tr>)}</tbody>
      </table>
    </div>}
    {(page > 0 || result?.has_more) && <nav className="checkout-pagination" aria-label="Páginas de ventas">
      <button type="button" disabled={page === 0} onClick={() => onPage(page - 1)}>Anterior</button>
      <span>Página {page + 1}</span>
      <button type="button" disabled={!result?.has_more} onClick={() => onPage(page + 1)}>Siguiente</button>
    </nav>}
  </section>;
}

function SaleReceipt({ token, visitId, onBack }: { token: string; visitId: string; onBack: () => void }) {
  const [sale, setSale] = useState<SaleDetail | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const back = useRef<HTMLButtonElement>(null);

  useEffect(() => { back.current?.focus(); }, []);
  useEffect(() => {
    const controller = new AbortController();
    checkoutService.sale(token, visitId, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setSale(data); },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    );
    return () => controller.abort();
  }, [token, visitId, reload]);

  return <section className="orders-panel" aria-labelledby="sale-heading">
    <div><button ref={back} type="button" onClick={onBack}>Volver a ventas</button></div>
    <div className="orders-panel-heading">
      <div>
        <h2 id="sale-heading">{sale ? `Venta de ${sale.payment.table_name}` : "Detalle de la venta"}</h2>
        {sale && <p className="orders-muted">{sale.payment.zone_name}</p>}
      </div>
      {sale && <div className="checkout-total">
        <span>Total pagado</span>
        <strong className="orders-amount">{formatMoney(sale.payment.total_cents)}</strong>
      </div>}
    </div>
    <p role="alert" className="orders-error orders-message">{error}</p>
    {!sale && !error && <p role="status">Cargando venta…</p>}
    {error && <div><button type="button" onClick={() => {
      setError("");
      setReload((value) => value + 1);
    }}>Reintentar</button></div>}
    {sale && <>
      <PaymentFacts payment={sale.payment} />
      <BillTickets tickets={sale.tickets} />
    </>}
  </section>;
}

export function SalesHistoryPage() {
  const { token } = useAuth();
  const [page, setPage] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  return <section className="orders-page checkout-page" aria-labelledby="sales-heading">
    <header className="module-heading">
      <h1 id="sales-heading" ref={heading} tabIndex={-1}>Historial de ventas</h1>
    </header>
    {token && (selectedId
      ? <SaleReceipt key={selectedId} token={token} visitId={selectedId} onBack={() => {
        setSelectedId(null);
        heading.current?.focus();
      }} />
      : <SaleList key={page} token={token} page={page} onPage={setPage} onOpen={setSelectedId} />)}
  </section>;
}
