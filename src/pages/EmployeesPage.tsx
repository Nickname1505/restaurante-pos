import { ModulePage } from "../components/ModulePage";

const features = [
  "Dar de alta, editar, suspender o dar de baja empleados.",
  "Asignar sucursal, puesto, rol y datos básicos de contacto.",
  "Crear o restablecer el PIN seguro de cuatro dígitos.",
  "Consultar actividad, turnos y último acceso de cada colaborador.",
] as const;

export function EmployeesPage() {
  return <ModulePage eyebrow="Administración" title="Catálogo de empleados" description="Administración del personal que utiliza las terminales del sistema." features={features} />;
}
