import { ModulePage } from "../components/ModulePage";

const features = [
  "Editar datos fiscales y comerciales: RFC, dirección, teléfono y logotipo.",
  "Configurar la plantilla de tickets, impuestos, moneda y folios.",
  "Asignar el rol físico de esta terminal como Caja, KDS o Tablet.",
  "Gestionar el servidor local, base de datos, respaldos y sincronización en nube.",
] as const;

export function SettingsPage() {
  return <ModulePage eyebrow="Administración" title="Configuración del sistema" description="Parámetros generales del restaurante, la terminal y la arquitectura Local-First." features={features} />;
}
