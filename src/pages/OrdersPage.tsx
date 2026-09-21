import { ModulePage } from "../components/ModulePage";

const features = [
  "Abrir comandas para una mesa o crear órdenes rápidas sin mesa.",
  "Explorar productos por categoría, buscar platillos y consultar disponibilidad.",
  "Agregar modificadores, notas de preparación, cantidades y tiempos de servicio.",
  "Enviar partidas a cocina o barra y mantener trazabilidad por mesero.",
] as const;

export function OrdersPage() {
  return <ModulePage eyebrow="Operación" title="Toma de pedidos y comandas" description="Captura ágil de órdenes con productos, modificadores e instrucciones de preparación." features={features} />;
}
