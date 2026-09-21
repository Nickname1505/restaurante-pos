import { ModulePage } from "../components/ModulePage";

const features = [
  "Mostrar el plano 2D del salón y sus zonas en tiempo real.",
  "Identificar mesas libres, ocupadas y por cobrar mediante colores de estado.",
  "Consultar capacidad, mesero asignado, tiempo de ocupación y total de cada mesa.",
  "Abrir, mover, unir y separar cuentas entre mesas.",
] as const;

export function SalonPage() {
  return <ModulePage eyebrow="Operación" title="Mapa de salón y mesas" description="Centro visual de la operación del salón y el estado actual de cada mesa." features={features} />;
}
