import type { EmployeeDirectoryEntry, EmployeeStatus } from "../../types/auth";
import { roleLabels } from "../../types/auth";

type EmployeeListProps = {
  employees: EmployeeDirectoryEntry[];
  currentEmployeeId: string;
  busyEmployeeId: string | null;
  onEdit: (employee: EmployeeDirectoryEntry) => void;
  onChangeStatus: (employee: EmployeeDirectoryEntry, status: EmployeeStatus) => Promise<void>;
  onDelete: (employee: EmployeeDirectoryEntry) => Promise<void>;
};

const statusLabels: Record<EmployeeStatus, string> = { activo: "Activo", suspendido: "Suspendido", baja: "Baja" };

/** Genera un avatar corto usando las primeras dos palabras del nombre. */
function initials(name: string) {
  return name.split(" ").slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

/** Muestra el directorio y expone las acciones administrativas por empleado. */
export function EmployeeList({ employees, currentEmployeeId, busyEmployeeId, onEdit, onChangeStatus, onDelete }: EmployeeListProps) {
  if (employees.length === 0) return <div className="employees-empty">Todavía no hay empleados registrados.</div>;

  return (
    <div className="employee-table-wrapper">
      <table className="employee-table" role="table" aria-labelledby="employee-directory">
        <thead role="rowgroup">
          <tr role="row">
            <th scope="col" role="columnheader">Empleado</th>
            <th scope="col" role="columnheader">Rol</th>
            <th scope="col" role="columnheader">Accesos</th>
            <th scope="col" role="columnheader">Estado</th>
            <th scope="col" role="columnheader">Acciones</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {employees.map((employee) => {
            const isCurrentEmployee = currentEmployeeId === employee.id;
            const isBusy = busyEmployeeId === employee.id;
            return (
              <tr key={employee.id} role="row">
                <th scope="row" role="rowheader">
                  <div className="employee-identity">
                    <span aria-hidden="true">{initials(employee.name)}</span>
                    <div><strong>{employee.name}</strong><small>{employee.id.slice(0, 8)}</small></div>
                  </div>
                </th>
                <td role="cell">
                  <span className="employee-cell-label" aria-hidden="true">Rol</span>
                  {roleLabels[employee.role]}
                </td>
                <td role="cell">
                  <span className="employee-cell-label" aria-hidden="true">Accesos</span>
                  <span className="permission-count">{employee.permissions.length} {employee.permissions.length === 1 ? "ventana" : "ventanas"}</span>
                </td>
                <td role="cell">
                  <span className="employee-cell-label" aria-hidden="true">Estado</span>
                  <span className={`employee-status status-${employee.status}`}><i aria-hidden="true" />{statusLabels[employee.status]}</span>
                </td>
                <td role="cell" className="employee-action-cell">
                  <div className="employee-actions">
                    <button type="button" className="table-action" onClick={() => onEdit(employee)} disabled={isBusy}>Editar</button>
                    <select
                      aria-label={`Cambiar estado de ${employee.name}`}
                      className="status-select"
                      disabled={isBusy || isCurrentEmployee}
                      value={employee.status}
                      onChange={(event) => void onChangeStatus(employee, event.target.value as EmployeeStatus)}
                    >
                      <option value="activo">Activo</option><option value="suspendido">Suspendido</option><option value="baja">Dar de baja</option>
                    </select>
                    <button type="button" className="table-action is-danger" onClick={() => void onDelete(employee)} disabled={isBusy || isCurrentEmployee}>Eliminar</button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
