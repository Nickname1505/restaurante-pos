import { useState, type FormEvent } from "react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import "../styles/Auth.css";

/** Solicita los datos mínimos cuando la instalación todavía no tiene usuarios. */
export function InitialSetupPage() {
  // Los datos permanecen locales hasta que el formulario se valida y se envía.
  const { createInitialAdmin } = useAuth();
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [setupSecret, setSetupSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    // Crea el único administrador inicial y abre su sesión automáticamente.
    event.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(pin)) return setError("El PIN debe contener exactamente seis números");
    if (pin !== confirmation) return setError("Los PIN no coinciden");
    setIsSubmitting(true);
    try {
      await createInitialAdmin(name, pin, setupSecret);
      setSetupSecret("");
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "No fue posible completar la configuración");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="auth-screen setup-screen">
      <section className="auth-brand-panel">
        <div className="auth-brand"><BrandLogo /><span className="auth-brand-label"><strong>Restaurante</strong><small>Configuración inicial</small></span></div>
        <div className="auth-welcome"><span className="auth-eyebrow">Primer inicio</span><h1>Preparemos el acceso principal</h1><p>Este usuario podrá crear empleados y configurar sus permisos.</p></div>
        <span className="local-badge"><i /> Base local conectada</span>
      </section>
      <section className="auth-form-panel">
        <form className="setup-card" onSubmit={handleSubmit}>
          <span className="setup-step">Paso único</span>
          <h2>Crear administrador</h2>
          <p>Registra al responsable inicial del sistema.</p>
          <label>Clave de instalación<input value={setupSecret} onChange={(event) => setSetupSecret(event.target.value)} type="password" autoComplete="off" minLength={32} required /><small>Usa la clave SETUP_SECRET configurada en el servidor.</small></label>
          <label>Nombre completo<input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={120} placeholder="Ej. Mario Ramírez" required /></label>
          <div className="setup-pin-row">
            <label>PIN de 6 dígitos<input value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} type="password" required /></label>
            <label>Confirmar PIN<input value={confirmation} onChange={(event) => setConfirmation(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} type="password" required /></label>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="primary-auth-button" disabled={isSubmitting} type="submit">{isSubmitting ? "Creando…" : "Crear administrador y continuar"}</button>
          <small className="auth-help">El PIN se almacena protegido con Argon2 y nunca se guarda como texto.</small>
        </form>
      </section>
    </main>
  );
}
