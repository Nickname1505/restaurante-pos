import { useContext, useEffect, useRef, useState } from "react";
import { EmployeeForm, type EmployeeFormValues } from "../components/employees/EmployeeForm";
import { EmployeeList } from "../components/employees/EmployeeList";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { ApiError } from "../services/api";
import { employeeService } from "../services/employeeService";
import type { EmployeeCreateInput, EmployeeDirectoryEntry, EmployeeStatus, EmployeeUpdateInput } from "../types/auth";
import "../styles/Employees.css";

function getEmployeeChanges(employee: EmployeeDirectoryEntry, values: EmployeeFormValues): EmployeeUpdateInput {
  const payload: EmployeeUpdateInput = { expected: {} };
  const name = values.name.trim().replace(/\s+/g, " ");
  if (name !== employee.name) {
    payload.name = name;
    payload.expected.name = employee.name;
  }
  if (values.role !== employee.role) {
    payload.role = values.role;
    payload.expected.role = employee.role;
  }
  if (values.permissions.length !== employee.permissions.length
    || values.permissions.some((permission) => !employee.permissions.includes(permission))) {
    payload.permissions = values.permissions;
    payload.expected.permissions = employee.permissions;
  }
  if (values.pin) {
    payload.pin = values.pin;
    payload.expected.pin_revision = employee.pin_revision;
  }
  return payload;
}

function isEditConflict(error: unknown) {
  return error instanceof ApiError && error.status === 409;
}

/** Administra altas, ediciones, estados, permisos y eliminación de empleados. */
export function EmployeesPage() {
  const { employee: currentEmployee, token } = useAuth();
  const unsavedChanges = useContext(UnsavedChangesContext);
  const [employees, setEmployees] = useState<EmployeeDirectoryEntry[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<EmployeeDirectoryEntry | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [busyEmployeeId, setBusyEmployeeId] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: "error" | "success" | "conflict"; text: string } | null>(null);
  const conflictNotice = useRef<HTMLSpanElement>(null);

  /** Obtiene el directorio completo usando el JWT de la sesión. */
  const loadEmployees = async (afterConflict = false) => {
    if (!token) return false;
    setIsLoading(true);
    try {
      setEmployees(await employeeService.list(token));
      return true;
    } catch (error) {
      setMessage({
        type: afterConflict ? "conflict" : "error",
        text: afterConflict ? "No se pudo recargar el directorio. Intenta de nuevo."
          : error instanceof Error ? error.message : "No se pudo cargar el personal",
      });
      return false;
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => { void loadEmployees(); }, [token]);
  useEffect(() => {
    if (message?.type === "conflict") conflictNotice.current?.focus();
  }, [message]);

  /** Abre el formulario vacío para registrar una cuenta nueva. */
  const openCreateForm = () => {
    setEditingEmployee(null);
    setMessage(null);
    setIsFormOpen(true);
  };

  /** Abre el formulario con los datos y permisos actuales del empleado. */
  const openEditForm = (employee: EmployeeDirectoryEntry) => {
    setEditingEmployee(employee);
    setMessage(null);
    setIsFormOpen(true);
  };

  /** Cierra el formulario y limpia el modo de edición. */
  const closeForm = () => {
    setIsFormOpen(false);
    setEditingEmployee(null);
  };

  const cancelForm = () => {
    if (unsavedChanges?.confirmDiscard() !== false) closeForm();
  };

  const reloadAfterConflict = async () => {
    if (isFormOpen && unsavedChanges?.confirmDiscard() === false) return;
    if (await loadEmployees(true)) {
      closeForm();
      setMessage(null);
    }
  };

  /** Decide entre alta y edición; en una edición el PIN vacío conserva el actual. */
  const saveEmployee = async (values: EmployeeFormValues) => {
    if (!token) return;
    setIsSaving(true);
    setMessage(null);
    try {
      if (editingEmployee) {
        const payload = getEmployeeChanges(editingEmployee, values);
        if (Object.keys(payload.expected).length === 0) {
          closeForm();
          return;
        }
        const updated = await employeeService.update(token, editingEmployee.id, payload);
        setEmployees((current) => current.map((item) => item.id === updated.id ? updated : item).sort((a, b) => a.name.localeCompare(b.name)));
        setMessage({ type: "success", text: `${updated.name} fue actualizado correctamente.` });
      } else {
        const payload: EmployeeCreateInput = { ...values, pin: values.pin };
        const created = await employeeService.create(token, payload);
        setEmployees((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
        setMessage({ type: "success", text: `${created.name} fue registrado correctamente.` });
      }
      closeForm();
    } catch (error) {
      setMessage({ type: isEditConflict(error) ? "conflict" : "error", text: error instanceof Error ? error.message : "No se pudo guardar el empleado" });
    } finally {
      setIsSaving(false);
    }
  };

  /** Cambia entre activo, suspendido y baja sin eliminar información histórica. */
  const changeStatus = async (employee: EmployeeDirectoryEntry, status: EmployeeStatus) => {
    if (!token || employee.status === status) return;
    setBusyEmployeeId(employee.id);
    setMessage(null);
    try {
      const updated = await employeeService.update(token, employee.id, { status, expected: { status: employee.status } });
      setEmployees((current) => current.map((item) => item.id === updated.id ? updated : item));
      setMessage({ type: "success", text: `El estado de ${updated.name} se actualizó correctamente.` });
    } catch (error) {
      setMessage({ type: isEditConflict(error) ? "conflict" : "error", text: error instanceof Error ? error.message : "No se pudo actualizar el estado" });
    } finally {
      setBusyEmployeeId(null);
    }
  };

  /** Solicita confirmación antes de eliminar definitivamente la cuenta. */
  const deleteEmployee = async (employee: EmployeeDirectoryEntry) => {
    if (!token) return;
    const confirmed = window.confirm(`¿Eliminar definitivamente la cuenta de ${employee.name}?\n\nEsta acción no equivale a dar de baja y no se puede deshacer.`);
    if (!confirmed) return;

    setBusyEmployeeId(employee.id);
    setMessage(null);
    try {
      await employeeService.remove(token, employee.id);
      setEmployees((current) => current.filter((item) => item.id !== employee.id));
      setMessage({ type: "success", text: `La cuenta de ${employee.name} fue eliminada.` });
    } catch (error) {
      setMessage({ type: "error", text: error instanceof Error ? error.message : "No se pudo eliminar la cuenta" });
    } finally {
      setBusyEmployeeId(null);
    }
  };

  return (
    <section className="employees-page">
      <div className="employees-heading">
        <div><h1>Empleados</h1><p>Personal, roles y accesos</p></div>
        {!isFormOpen && <button className="primary-button" type="button" onClick={openCreateForm}>Nuevo empleado</button>}
      </div>

      {message && (
        <div className={`page-message ${message.type === "success" ? "is-success" : "is-error"}`}>
          <span
            role={message.type === "success" ? "status" : "alert"}
            ref={conflictNotice}
            tabIndex={message.type === "conflict" ? -1 : undefined}
          >
            <strong>{message.type === "success" ? "Listo. " : "Error. "}</strong>{message.text}
          </span>
          {message.type === "conflict"
            ? <button type="button" className="secondary-button" onClick={reloadAfterConflict} disabled={isSaving || isLoading}>Recargar directorio</button>
            : <button type="button" className="secondary-button" onClick={() => setMessage(null)}>Cerrar aviso</button>}
        </div>
      )}

      {isFormOpen ? (
        <div className="employee-panel">
          <div className="employee-panel__header">
            <h2>{editingEmployee ? `Editar a ${editingEmployee.name}` : "Nuevo empleado"}</h2>
            <button className="secondary-button" type="button" onClick={cancelForm} disabled={isSaving || isLoading}>Cerrar</button>
          </div>
          <EmployeeForm key={editingEmployee?.id ?? "new"} employee={editingEmployee ?? undefined} isSaving={isSaving || isLoading} onCancel={cancelForm} onSubmit={saveEmployee} />
        </div>
      ) : (
        <div className="employee-panel">
          <div className="employee-panel__header">
            <h2 id="employee-directory">Directorio</h2>
            {!isLoading && <span className="employee-total">{employees.length} {employees.length === 1 ? "empleado" : "empleados"}</span>}
          </div>
          {isLoading ? <div className="employees-loading" role="status">Cargando personal…</div> : <EmployeeList employees={employees} currentEmployeeId={currentEmployee?.id ?? ""} busyEmployeeId={busyEmployeeId} onEdit={openEditForm} onChangeStatus={changeStatus} onDelete={deleteEmployee} />}
          <details className="employee-status-guide">
            <summary>Qué significan los estados y acciones</summary>
            <ul>
              <li><strong>Suspendido.</strong> Bloquea el acceso temporalmente. La cuenta puede reactivarse.</li>
              <li><strong>Baja.</strong> Bloquea el acceso y conserva la cuenta en el historial.</li>
              <li><strong>Eliminar.</strong> Borra la cuenta definitivamente.</li>
            </ul>
          </details>
        </div>
      )}
    </section>
  );
}
