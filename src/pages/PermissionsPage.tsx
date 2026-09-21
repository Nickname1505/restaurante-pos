import { ModulePage } from "../components/ModulePage";

const features = [
  "Asignar permisos granulares por empleado o rol.",
  "Controlar quién puede cobrar, descontar, cancelar, reabrir o ver la caja.",
  "Definir acciones que requieren autorización de un superior mediante PIN.",
  "Auditar cambios de permisos y aplicar plantillas por puesto.",
] as const;

export function PermissionsPage() {
  return <ModulePage eyebrow="Administración" title="Matriz de permisos" description="Control granular de las acciones disponibles para cada usuario del POS." features={features} />;
}
