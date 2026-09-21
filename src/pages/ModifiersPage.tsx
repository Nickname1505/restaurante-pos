import { ModulePage } from "../components/ModulePage";

const features = [
  "Crear grupos de modificadores obligatorios u opcionales.",
  "Configurar ingredientes removibles, extras y sus costos adicionales.",
  "Definir selecciones mínimas, máximas y opciones predeterminadas.",
  "Asignar los grupos a uno o varios productos del catálogo.",
] as const;

export function ModifiersPage() {
  return <ModulePage eyebrow="Administración" title="Grupos de modificadores" description="Reglas de personalización para ingredientes, términos, tamaños y extras." features={features} />;
}
