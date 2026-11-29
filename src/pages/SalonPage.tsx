import { useEffect, useRef, useState, type FormEvent } from "react";
import { TableOrders } from "../components/salon/TableOrders";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/api";
import { diningService } from "../services/diningService";
import type { SalonTable, SalonZone, VisitOpen } from "../types/dining";
import type { SalonTicket } from "../types/orders";
import "../styles/Salon.css";

const byName = new Intl.Collator("es-MX", { numeric: true });
const byTime = new Intl.DateTimeFormat("es-MX", { dateStyle: "short", timeStyle: "short" });
const POLL_INTERVAL_MS = 5_000;

function formatCapacity(capacity: number) {
  return capacity === 1 ? "1 plaza" : `${capacity} plazas`;
}

function TableStatus({ occupied }: { occupied: boolean }) {
  return <span className="salon-status" data-state={occupied ? "occupied" : "free"}>
    <i aria-hidden="true" />{occupied ? "Ocupada" : "Libre"}
  </span>;
}

function TableActions({ table, token, disabled, releaseBlock, refresh }: {
  table: SalonTable;
  token: string;
  disabled: boolean;
  releaseBlock: string;
  refresh: () => void;
}) {
  const [people, setPeople] = useState("1");
  const [attempt, setAttempt] = useState<VisitOpen | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");
  const { visit } = table;

  useEffect(() => {
    if (releaseBlock) setError("");
  }, [releaseBlock]);

  async function save(opening: VisitOpen | null) {
    setError("");
    setIsSaving(true);
    try {
      if (opening) await diningService.openTable(token, table.id, opening);
      else if (visit) await diningService.releaseTable(token, table.id, visit.id);
      setAttempt(null);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500) setAttempt(null);
      setError(cause instanceof Error ? cause.message : "No se pudo confirmar la operación.");
    } finally {
      refresh();
      setIsSaving(false);
    }
  }

  function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled || isSaving) return;
    const opening = attempt ?? { visit_id: crypto.randomUUID(), people: Number(people) };
    setAttempt(opening);
    void save(opening);
  }

  function release() {
    if (disabled || isSaving || releaseBlock) return;
    if (!window.confirm(`¿Liberar ${table.name}? Se cerrará la atención actual.`)) return;
    void save(null);
  }

  return (
    <div className="salon-action">
      {visit ? (
        <>
          <button className="salon-button" type="button" onClick={release} disabled={disabled || isSaving}
            aria-disabled={Boolean(releaseBlock) || undefined}
            aria-describedby={releaseBlock ? "salon-release-message" : undefined}>
            {isSaving ? "Liberando…" : "Liberar mesa"}
          </button>
          <p id="salon-release-message" className="salon-release-message salon-muted" role="status">
            {releaseBlock}
          </p>
        </>
      ) : (
        <form onSubmit={open}>
          <label>
            Personas
            <input type="number" min={1} max={table.capacity} step={1} required value={people}
              onChange={(event) => setPeople(event.target.value)} readOnly={Boolean(attempt)} disabled={disabled || isSaving} />
          </label>
          <button className="salon-button salon-primary" type="submit" disabled={disabled || isSaving}>
            {isSaving ? "Abriendo…" : attempt ? "Reintentar apertura" : "Abrir mesa"}
          </button>
        </form>
      )}
      {error && !releaseBlock && <p className="salon-action-error" role="alert">{error}</p>}
    </div>
  );
}

export function SalonPage() {
  const { token, canAccess } = useAuth();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<"plan" | "list">("plan");
  const [zones, setZones] = useState<SalonZone[] | null>(null);
  const [readError, setReadError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const detailPanel = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function read(activeToken: string) {
      try {
        const result = await diningService.readSalon(activeToken, controller.signal);
        if (controller.signal.aborted) return;
        setZones(result.map((zone) => ({ ...zone, tables: [...zone.tables].sort((a, b) => byName.compare(a.name, b.name)) })));
        setReadError("");
      } catch (error) {
        if (!controller.signal.aborted) setReadError(error instanceof Error ? error.message : "No se pudo cargar el salón.");
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
          timer = window.setTimeout(() => void read(activeToken), POLL_INTERVAL_MS);
        }
      }
    }
    void read(token);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [token, refresh]);

  function requestRefresh() {
    setIsLoading(true);
    setRefresh((value) => value + 1);
  }

  const selectedZone = zones?.find((zone) => zone.tables.some((table) => table.id === selectedId)) ?? zones?.[0];
  const selectedTable = selectedZone?.tables.find((table) => table.id === selectedId) ?? selectedZone?.tables[0];
  const selectedTickets: SalonTicket[] = selectedTable?.sent_tickets ?? selectedTable?.ready_tickets?.map((ticket) => ({
    id: ticket.id, kitchen_status: "lista", status_at: ticket.ready_at, lines: ticket.lines,
  })) ?? [];
  const activeTickets = selectedTickets.filter((ticket) => ticket.kitchen_status !== "cancelada");
  const hasUndeliveredTickets = activeTickets.some((ticket) => ticket.kitchen_status !== "entregada");
  const allTicketsDelivered = activeTickets.length > 0 && !hasUndeliveredTickets;
  const canViewOrders = canAccess("pedidos_comandas");
  const canViewBill = allTicketsDelivered && canAccess("caja_cobro");
  const releaseBlock = hasUndeliveredTickets
    ? "Confirma todas las entregas antes de liberar la mesa."
    : allTicketsDelivered && !selectedTable?.has_payment
      ? "Liquida la cuenta en Caja antes de liberar la mesa."
      : "";

  return (
    <section className="salon-page" aria-labelledby="salon-title">
      <div className="salon-heading">
        <h1 id="salon-title">Salón</h1>
        <div className="salon-tools">
          {selectedTable && <div className="salon-view" role="group" aria-label="Vista de mesas">
            <button type="button" aria-pressed={view === "plan"} onClick={() => setView("plan")}>Plano</button>
            <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")}>Lista</button>
          </div>}
          {zones && !readError && <button className="salon-button" type="button" disabled={isLoading} onClick={requestRefresh}>Actualizar</button>}
        </div>
      </div>

      {!zones && isLoading && <p role="status">Cargando el salón…</p>}
      {readError && <div className="salon-feedback">
        <p role="alert">{zones ? "No se pudo actualizar el salón. Se muestran los últimos datos disponibles. " : ""}{readError}</p>
        <button className="salon-button" type="button" disabled={isLoading} onClick={requestRefresh}>Reintentar</button>
      </div>}
      {zones?.length === 0 && !readError && <div className="salon-zone">
        <h2>No hay mesas activas</h2>
        <p className="salon-muted">Configura una zona y sus mesas para empezar a operar.</p>
        {canAccess("zonas_mesas") && <a href="#/salon/configuracion">Ir a Zonas y mesas</a>}
      </div>}

      {selectedZone && selectedTable && zones && (
        <div className="salon-workspace">
          <div className="salon-zones" data-view={view}>
            {zones.map((zone) => (
              <section className="salon-zone" key={zone.id} aria-label={zone.name}>
                <h2>{zone.name}</h2>
                <div className="salon-tables">
                  {zone.tables.map((table) => {
                    const isSelected = selectedTable.id === table.id;
                    const readyCount = table.ready_tickets?.length ?? 0;
                    return (
                      <div className="salon-table-choice" key={table.id}>
                        <button className="salon-table" type="button" data-state={table.visit ? "occupied" : "free"} aria-pressed={isSelected} onClick={() => setSelectedId(table.id)}>
                          <strong>{table.name}</strong>
                          <TableStatus occupied={Boolean(table.visit)} />
                          <span className="salon-muted">{formatCapacity(table.capacity)}</span>
                          {readyCount > 0 && <span className="salon-ready-badge">
                            {readyCount === 1 ? "1 comanda lista" : `${readyCount} comandas listas`}
                          </span>}
                        </button>
                        {isSelected && (
                          <button className="salon-button salon-detail-trigger" type="button"
                            aria-label={`Ver detalle de ${table.name}`} aria-controls="salon-table-detail"
                            onClick={() => detailPanel.current?.focus()}>
                            Ver detalle
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
          <aside ref={detailPanel} id="salon-table-detail" className="salon-detail" aria-labelledby="salon-table-heading" tabIndex={-1}>
            <div aria-live="polite">
              <p className="salon-muted">{selectedZone.name}</p>
              <h2 id="salon-table-heading">{selectedTable.name}</h2>
              <TableStatus occupied={Boolean(selectedTable.visit)} />
              <dl className="salon-facts">
                <div><dt>Capacidad</dt><dd>{formatCapacity(selectedTable.capacity)}</dd></div>
                {selectedTable.visit && <>
                  <div><dt>Personas</dt><dd>{selectedTable.visit.people}</dd></div>
                  <div><dt>Apertura</dt><dd><time dateTime={selectedTable.visit.opened_at}>{byTime.format(new Date(selectedTable.visit.opened_at))}</time></dd></div>
                  <div><dt>Abrió</dt><dd>{selectedTable.visit.opened_by}</dd></div>
                </>}
              </dl>
            </div>
            {token && selectedTable.visit && <TableOrders key={selectedTable.visit.id} token={token}
              tickets={selectedTickets} disabled={isLoading || Boolean(readError)} refresh={requestRefresh} />}
            {selectedTable.visit && !readError && (canViewOrders || canViewBill) && (
              <div className="salon-table-links">
                {canViewOrders && <a className="salon-button salon-primary" href={`#/pedidos?visita=${selectedTable.visit.id}`}>Ver comanda</a>}
                {canViewBill && <a className="salon-button" href={`#/caja?visita=${selectedTable.visit.id}`}>Ver precuenta</a>}
              </div>
            )}
            {token && <TableActions key={selectedTable.id + (selectedTable.visit?.id ?? "")} table={selectedTable}
              token={token} disabled={isLoading || Boolean(readError)}
              releaseBlock={releaseBlock}
              refresh={requestRefresh} />}
          </aside>
        </div>
      )}
    </section>
  );
}
