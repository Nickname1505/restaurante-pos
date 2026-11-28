import "../styles/BrandLogo.css";

export function BrandLogo({ twoTone = false }: { twoTone?: boolean }) {
  if (twoTone) {
    return (
      <svg className="brand-logo brand-logo--two-tone" viewBox="284 284 1480 1480" aria-hidden="true" focusable="false">
        <use className="brand-logo-ring" href="/logo_vectorizado.svg#logo-aro" />
        <use href="/logo_vectorizado.svg#logo-tazon" />
      </svg>
    );
  }

  return <span className="brand-logo" aria-hidden="true" />;
}
