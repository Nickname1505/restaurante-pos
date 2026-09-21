import { ModulePage } from "../components/ModulePage";

const features = [
  "Crear, editar, ordenar y desactivar categorías del menú.",
  "Administrar nombre, descripción, precio, impuestos e imagen de cada producto.",
  "Asignar productos a estaciones de preparación y grupos de modificadores.",
  "Mantener variantes, etiquetas y disponibilidad por sucursal.",
] as const;

export function ProductsPage() {
  return <ModulePage eyebrow="Administración" title="Categorías y productos" description="Catálogo central de platillos, bebidas, precios y organización del menú." features={features} />;
}
