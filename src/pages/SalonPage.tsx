import { useRef, useState, type Ref } from "react";
import "../styles/Salon.css";

type OrderLine = { name: string; quantity: number; unitPrice: number };
type SampleTable = { id: string; zone: "Interior" | "Terraza" } & (
  | { state: "free"; seats: number }
  | { state: "occupied" | "due"; people: number; minutes: number; server: string; order: OrderLine[] }
);

// El salón operativo se conectará a datos reales cuando se desarrolle el módulo de mesas.
const sampleTables: SampleTable[] = [
  { id: "01", zone: "Interior", state: "free", seats: 2 },
  {
    id: "02", zone: "Interior", state: "occupied", people: 4, minutes: 28, server: "Luis",
    order: [
      { name: "Tacos de arrachera", quantity: 3, unitPrice: 150 },
      { name: "Agua fresca", quantity: 2, unitPrice: 45 },
    ],
  },
  {
    id: "03", zone: "Interior", state: "occupied", people: 2, minutes: 14, server: "Ana",
    order: [
      { name: "Quesadillas", quantity: 2, unitPrice: 85 },
      { name: "Limonada", quantity: 2, unitPrice: 45 },
    ],
  },
  {
    id: "04", zone: "Interior", state: "due", people: 3, minutes: 42, server: "Ana",
    order: [
      { name: "Enchiladas", quantity: 3, unitPrice: 145 },
      { name: "Agua fresca", quantity: 2, unitPrice: 45 },
      { name: "Flan", quantity: 1, unitPrice: 95 },
    ],
  },
  { id: "05", zone: "Terraza", state: "free", seats: 4 },
  {
    id: "06", zone: "Terraza", state: "occupied", people: 2, minutes: 11, server: "Luis",
    order: [{ name: "Tostadas", quantity: 2, unitPrice: 90 }],
  },
];

const states = { free: "Libre", occupied: "Ocupada", due: "Por cobrar" };
const zones = ["Interior", "Terraza"] as const;
const money = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });

function TableStatus({ state }: { state: SampleTable["state"] }) {
  return <span className="salon-status" data-state={state}><i aria-hidden="true" />{states[state]}</span>;
}

function TableDetail({ table, detailRef }: { table: SampleTable; detailRef: Ref<HTMLElement> }) {
  return (
    <aside ref={detailRef} id="salon-table-detail" className="salon-detail" aria-labelledby="salon-table-heading" tabIndex={-1}>
      <div aria-live="polite">
        <p className="salon-muted">{table.zone}</p>
        <h2 id="salon-table-heading">Mesa {table.id}</h2>
        <TableStatus state={table.state} />
        <dl className="salon-facts">
          {table.state === "free" ? (
            <div><dt>Capacidad</dt><dd>{table.seats} plazas</dd></div>
          ) : (
            <>
              <div><dt>Personas</dt><dd>{table.people}</dd></div>
              <div><dt>Tiempo en mesa</dt><dd>{table.minutes} min</dd></div>
              <div><dt>Atiende</dt><dd>{table.server}</dd></div>
            </>
          )}
        </dl>
        {table.state !== "free" && (
          <div className="salon-total">
            <span>Total</span>
            <strong>{money.format(table.order.reduce((total, line) => total + line.quantity * line.unitPrice, 0))}</strong>
          </div>
        )}
      </div>
      {table.state !== "free" && (
        <details className="salon-receipt" key={table.id}>
          <summary>{table.state === "due" ? "Ver cuenta" : "Ver comanda"}</summary>
          <ul aria-label="Consumo de ejemplo">
            {table.order.map((line) => (
              <li key={line.name}><span>{line.quantity} × {line.name}</span><span>{money.format(line.quantity * line.unitPrice)}</span></li>
            ))}
          </ul>
        </details>
      )}
    </aside>
  );
}

export function SalonPage() {
  const [selectedTable, setSelectedTable] = useState(sampleTables[3]);
  const [view, setView] = useState<"plan" | "list">("plan");
  const detailPanel = useRef<HTMLElement>(null);

  return (
    <section className="salon-page" aria-labelledby="salon-title">
      <div className="salon-heading">
        <div>
          <h1 id="salon-title">Salón</h1>
          <p>Vista de ejemplo con mesas y cuentas simuladas</p>
        </div>
        <div className="salon-view" role="group" aria-label="Vista de mesas">
          <button type="button" aria-pressed={view === "plan"} onClick={() => setView("plan")}>Plano</button>
          <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")}>Lista</button>
        </div>
      </div>
      <div className="salon-workspace">
        <div className="salon-zones" data-view={view}>
          {zones.map((zone) => (
            <section className="salon-zone" key={zone} aria-label={zone}>
              <h2>{zone}</h2>
              <div className="salon-tables">
                {sampleTables.filter((table) => table.zone === zone).map((table) => {
                  const isSelected = selectedTable.id === table.id;
                  return (
                    <div className="salon-table-choice" key={table.id}>
                      <button
                        className="salon-table"
                        data-state={table.state}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => setSelectedTable(table)}
                      >
                        <strong>Mesa {table.id}</strong>
                        <TableStatus state={table.state} />
                        <span className="salon-muted">
                          {table.state === "free" ? table.seats + " plazas" : table.people + " personas · " + table.minutes + " min"}
                        </span>
                      </button>
                      {isSelected && (
                        <button
                          className="salon-detail-trigger"
                          type="button"
                          aria-label={`Ver detalle de mesa ${table.id}`}
                          aria-controls="salon-table-detail"
                          onClick={() => detailPanel.current?.focus()}
                        >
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
        <TableDetail table={selectedTable} detailRef={detailPanel} />
      </div>
    </section>
  );
}
