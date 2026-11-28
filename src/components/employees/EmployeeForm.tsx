import { useContext, useEffect, useState, type FormEvent } from "react";
import { navigationGroups } from "../../config/navigation";
import type { Employee, EmployeeRole, Permission } from "../../types/auth";
import { roleLabels } from "../../types/auth";
import { useAuth } from "../../context/AuthContext";
import { UnsavedChangesContext } from "../../context/UnsavedChangesContext";

/** Valores compartidos por el alta y la edición; el PIN puede quedar vacío al editar. */
export type EmployeeFormValues = {
  name: string;
  role: EmployeeRole;
  pin: string;
  permissions: Permission[];
};

type EmployeeFormProps = {
  employee?: Employee;
  isSaving: boolean;
  onCancel: () => void;
  onSubmit: (values: EmployeeFormValues) => Promise<void>;
};

const roles: EmployeeRole[] = ["gerente", "cajero", "mesero", "cocina", "administrador"];

/** Formulario reutilizable para crear o editar datos y ventanas autorizadas. */
export function EmployeeForm({ employee, isSaving, onCancel, onSubmit }: EmployeeFormProps) {
  const { employee: actor } = useAuth();
  const reportUnsavedChanges = useContext(UnsavedChangesContext)?.report;
  const isAdmin = actor?.role === "administrador";
  const canEditPrivileges = isAdmin || !employee;
  const availableRoles = isAdmin ? roles : roles.filter((item) => item !== "administrador");
  const [name, setName] = useState(employee?.name ?? "");
  const [role, setRole] = useState<EmployeeRole>(employee?.role ?? "mesero");
  const [pin, setPin] = useState("");
  const initialPermissions = employee?.permissions ?? (["salon_mesas", "pedidos_comandas"] as Permission[]).filter(
    (permission) => isAdmin || actor?.permissions.includes(permission),
  );
  const [permissions, setPermissions] = useState<Permission[]>(initialPermissions);
  const hasChanges = name !== (employee?.name ?? "") || role !== (employee?.role ?? "mesero") || pin !== ""
    || permissions.length !== initialPermissions.length || permissions.some((permission) => !initialPermissions.includes(permission));

  useEffect(() => {
    reportUnsavedChanges?.(hasChanges);
    return () => reportUnsavedChanges?.(false);
  }, [hasChanges, reportUnsavedChanges]);

  /** Agrega o retira una sola ventana sin afectar los demás permisos. */
  const togglePermission = (permission: Permission) => {
    setPermissions((current) => current.includes(permission)
      ? current.filter((item) => item !== permission)
      : [...current, permission]);
  };

  /** Entrega los valores validados al contenedor que llama la API. */
  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    await onSubmit({ name, role, pin, permissions });
  };

  return (
    <form className="employee-form" onSubmit={handleSubmit}>
      <h3 className="form-section-title">Datos del empleado</h3>
      <div className="form-grid">
        <label className="field-wide">Nombre completo<input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={120} placeholder="Nombre y apellidos" required disabled={isSaving} /></label>
        <label>Rol<select value={role} disabled={isSaving || !canEditPrivileges} onChange={(event) => setRole(event.target.value as EmployeeRole)}>{availableRoles.map((item) => <option key={item} value={item}>{roleLabels[item]}</option>)}</select></label>
        <label>
          {employee ? "Nuevo PIN (opcional)" : "PIN personal"}
          <input value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} placeholder="••••••" type="password" required={!employee} disabled={isSaving} />
          <small>{employee ? "Déjalo vacío para conservar el PIN actual." : "Debe ser único y contener 6 números."}</small>
        </label>
      </div>

      <h3 className="form-section-title permissions-title">Acceso a ventanas</h3>
      <div className="permission-groups">
        {navigationGroups.map((group) => (
          <fieldset className="permission-group" key={group.title}>
            <legend>{group.title}</legend>
            <div className="permission-grid">
              {group.items.map((item) => (
                <label className={permissions.includes(item.permission) ? "permission-option is-selected" : "permission-option"} key={item.path}>
                  <input type="checkbox" disabled={isSaving || !canEditPrivileges || (!isAdmin && !actor?.permissions.includes(item.permission))} checked={permissions.includes(item.permission)} onChange={() => togglePermission(item.permission)} />
                  <span>{item.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>

      <div className="employee-form-actions"><button type="button" className="secondary-button" onClick={onCancel} disabled={isSaving}>Cancelar</button><button type="submit" className="primary-button" disabled={isSaving}>{isSaving ? "Guardando…" : employee ? "Guardar cambios" : "Registrar empleado"}</button></div>
    </form>
  );
}
