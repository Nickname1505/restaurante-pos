import { useContext, useEffect, useState } from "react";
import { EmployeeForm, type EmployeeFormValues } from "../components/employees/EmployeeForm";
import { EmployeeList } from "../components/employees/EmployeeList";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { employeeService } from "../services/employeeService";
import type { Employee, EmployeeCreateInput, EmployeeStatus, EmployeeUpdateInput } from "../types/auth";
import "../styles/Employees.css";

/** Administra altas, ediciones, estados, permisos y eliminación de empleados. */
export function EmployeesPage() {
  const { employee: currentEmployee, token } = useAuth();
  const unsavedChanges = useContext(UnsavedChangesContext);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [busyEmployeeId, setBusyEmployeeId] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: "error" | "success"; text: string } | null>(null);

  /** Obtiene el directorio completo usando el JWT de la sesión. */
  const loadEmployees = async () => {
    if (!token) return;
    setIsLoading(true);
    try {
      setEmployees(await employeeService.list(token));
    } catch (error) {
      setMessage({ type: "error", text: error instanceof Error ? error.message : "No se pudo cargar el personal" });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => { void loadEmployees(); }, [token]);

  /** Abre el formulario vacío para registrar una cuenta nueva. */
  const openCreateForm = () => {
    setEditingEmployee(null);
    setMessage(null);
    setIsFormOpen(true);
  };

  /** Abre el formulario con los datos y permisos actuales del empleado. */
  const openEditForm = (employee: Employee) => {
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

  /** Decide entre alta y edición; en una edición el PIN vacío conserva el actual. */
  const saveEmployee = async (values: EmployeeFormValues) => {
    if (!token) return;
    setIsSaving(true);
    setMessage(null);
    try {
      if (editingEmployee) {
        const payload: EmployeeUpdateInput = {
          name: values.name,
          role: values.role,
          permissions: values.permissions,
          ...(values.pin ? { pin: values.pin } : {}),
        };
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
      setMessage({ type: "error", text: error instanceof Error ? error.message : "No se pudo guardar el empleado" });
    } finally {
      setIsSaving(false);
    }
  };

  /** Cambia entre activo, suspendido y baja sin eliminar información histórica. */
  const changeStatus = async (employee: Employee, status: EmployeeStatus) => {
    if (!token || employee.status === status) return;
    setBusyEmployeeId(employee.id);
    setMessage(null);
    try {
      const updated = await employeeService.changeStatus(token, employee.id, status);
      setEmployees((current) => current.map((item) => item.id === updated.id ? updated : item));
      setMessage({ type: "success", text: `El estado de ${updated.name} se actualizó correctamente.` });
    } catch (error) {
      setMessage({ type: "error", text: error instanceof Error ? error.message : "No se pudo actualizar el estado" });
    } finally {
      setBusyEmployeeId(null);
    }
  };

  /** Solicita confirmación antes de eliminar definitivamente la cuenta. */
  const deleteEmployee = async (employee: Employee) => {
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
        <div className={`page-message is-${message.type}`}>
          <span role={message.type === "error" ? "alert" : "status"}>
            <strong>{message.type === "error" ? "Error. " : "Listo. "}</strong>{message.text}
          </span>
          <button type="button" className="secondary-button" onClick={() => setMessage(null)}>Cerrar aviso</button>
        </div>
      )}

      {isFormOpen ? (
        <div className="employee-panel">
          <div className="employee-panel__header">
            <h2>{editingEmployee ? `Editar a ${editingEmployee.name}` : "Nuevo empleado"}</h2>
            <button className="secondary-button" type="button" onClick={cancelForm} disabled={isSaving}>Cerrar</button>
          </div>
          <EmployeeForm key={editingEmployee?.id ?? "new"} employee={editingEmployee ?? undefined} isSaving={isSaving} onCancel={cancelForm} onSubmit={saveEmployee} />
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
