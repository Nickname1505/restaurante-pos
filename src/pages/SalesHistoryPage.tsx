import { ModulePage } from "../components/ModulePage";

const features = [
  "Consultar comandas y ventas actuales o históricas.",
  "Filtrar por fecha, folio, mesero, estado y método de pago.",
  "Abrir el detalle de productos, modificaciones, pagos e impuestos de una orden.",
  "Reimprimir comprobantes y exportar resultados autorizados.",
] as const;

export function SalesHistoryPage() {
  return <ModulePage eyebrow="Gestión y auditoría" title="Historial de comandas y ventas" description="Consulta detallada y trazable de la actividad comercial del restaurante." features={features} />;
}
