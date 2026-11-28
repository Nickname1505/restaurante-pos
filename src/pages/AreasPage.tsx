import { ModulePage } from "../components/ModulePage";

const features = [
  "Crear y editar zonas como Salón, Terraza, Barra o privados.",
  "Diseñar el plano mediante posición, forma y tamaño de las mesas.",
  "Configurar número, nombre, capacidad y disponibilidad de cada mesa.",
  "Guardar distribuciones por sucursal y publicarlas a las terminales.",
] as const;

export function AreasPage() {
  return <ModulePage eyebrow="Administración" title="Gestión de salón y zonas" description="Diseñador de áreas y mesas que alimentará el mapa operativo del restaurante." features={features} />;
}
