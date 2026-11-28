type ModulePageProps = {
  eyebrow: string;
  title: string;
  description: string;
  features: readonly string[];
};

export function ModulePage({ eyebrow, title, description, features }: ModulePageProps) {
  return (
    <section className="module-page">
      <div className="module-heading">
        <span className="module-eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>

      <div className="scope-card">
        <div className="scope-card__header">
          <div>
            <span className="scope-label">Alcance del módulo</span>
            <h2>Funciones planeadas</h2>
          </div>
          <span className="planning-badge">Por desarrollar</span>
        </div>
        <ul className="feature-list">
          {features.map((feature) => (
            <li key={feature}>
              <span className="feature-check" aria-hidden="true">✓</span>
              <span>{feature}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
