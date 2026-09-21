import { ModulePage } from "../components/ModulePage";

const features = [
  "Generar cortes X parciales sin cerrar la operación del turno.",
  "Ejecutar cortes Z definitivos y bloquear movimientos posteriores del día.",
  "Desglosar efectivo, tarjetas, propinas, descuentos, retiros y otros movimientos.",
  "Comparar montos esperados contra declarados y registrar diferencias de caja.",
] as const;

export function CashClosingsPage() {
  return <ModulePage eyebrow="Gestión y auditoría" title="Cierres y cortes de caja" description="Arqueos parciales y definitivos con desglose completo de los movimientos." features={features} />;
}
