import { ModulePage } from "../components/ModulePage";

const features = [
  "Registrar platillos cancelados, devueltos o modificados después del despacho.",
  "Guardar motivo, fecha, usuario solicitante y PIN de quien autorizó.",
  "Indicar si el movimiento produjo merma y cuantificar su costo.",
  "Filtrar eventos y conservar una bitácora inalterable para auditoría.",
] as const;

export function AuditLogPage() {
  return <ModulePage eyebrow="Gestión y auditoría" title="Cancelaciones y mermas" description="Bitácora de movimientos sensibles con autorización y trazabilidad completa." features={features} />;
}
