import { ModulePage } from "../components/ModulePage";

const features = [
  "Mostrar el estado en línea, sin conexión o con error de cada impresora.",
  "Supervisar colas de impresión de cocina, barra y caja.",
  "Reintentar trabajos fallidos y consultar el detalle del error.",
  "Ejecutar pruebas de impresión y validar la asignación por estación.",
] as const;

export function PrintersPage() {
  return <ModulePage eyebrow="Gestión y auditoría" title="Monitor de impresoras" description="Supervisión de impresoras térmicas y sus colas locales de trabajo." features={features} />;
}
