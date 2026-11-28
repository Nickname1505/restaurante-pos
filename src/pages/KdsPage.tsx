import { ModulePage } from "../components/ModulePage";

const features = [
  "Visualizar comandas en columnas PENDIENTE, EN PREPARACIÓN y LISTO.",
  "Separar producción por estación de cocina o barra.",
  "Medir tiempo transcurrido y resaltar órdenes retrasadas.",
  "Marcar partidas y comandas como iniciadas, listas o entregadas.",
] as const;

export function KdsPage() {
  return <ModulePage eyebrow="Operación" title="Monitor KDS Cocina / Barra" description="Tablero de producción en tiempo real para coordinar cocina, barra y servicio." features={features} />;
}
