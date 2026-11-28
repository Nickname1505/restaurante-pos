import { ModulePage } from "../components/ModulePage";

const features = [
  "Deshabilitar temporalmente productos o modificadores sin existencia.",
  "Buscar y filtrar artículos agotados por categoría o estación.",
  "Definir reactivación manual o automática para el siguiente día.",
  "Sincronizar el estado 86 con terminales, comandas y canales de venta.",
] as const;

export function SoldOutPage() {
  return <ModulePage eyebrow="Administración" title="Control de agotados · 86" description="Apagado rápido de artículos no disponibles sin alterar el catálogo permanente." features={features} />;
}
