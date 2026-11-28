import { ModulePage } from "../components/ModulePage";

const features = [
  "Analizar ventas totales por día, hora, categoría y método de pago.",
  "Consultar los platillos más vendidos y su participación en ingresos.",
  "Comparar rendimiento, ventas, descuentos y tickets por mesero.",
  "Medir tiempos promedio de preparación y cumplimiento de KPIs del KDS.",
] as const;

export function ReportsPage() {
  return <ModulePage eyebrow="Administración" title="Reportes y métricas clave" description="Indicadores operativos y comerciales para la toma de decisiones gerenciales." features={features} />;
}
