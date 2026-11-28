import { ModulePage } from "../components/ModulePage";

const features = [
  "Crear órdenes de mostrador, para llevar y de entrega a domicilio.",
  "Registrar datos básicos del cliente, dirección y referencias de entrega.",
  "Asignar horarios de recolección, repartidores y tiempos estimados.",
  "Dar seguimiento al flujo recibido, preparando, listo, en ruta y entregado.",
] as const;

export function TakeoutPage() {
  return <ModulePage eyebrow="Operación" title="Domicilio y para llevar" description="Gestión de comandas que no requieren una mesa asignada." features={features} />;
}
