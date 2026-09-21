import { ModulePage } from "../components/ModulePage";

const features = [
  "Consultar y dividir cuentas por persona, producto o monto.",
  "Aplicar descuentos autorizados y registrar su motivo y responsable.",
  "Procesar pagos en efectivo, tarjeta o métodos combinados y calcular cambio.",
  "Emitir, reimprimir o enviar tickets y facturas según la configuración fiscal.",
] as const;

export function CheckoutPage() {
  return <ModulePage eyebrow="Operación" title="Caja y cobro" description="Terminal para liquidar cuentas con control de pagos, descuentos y comprobantes." features={features} />;
}
