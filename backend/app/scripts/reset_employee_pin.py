from getpass import getpass

from sqlalchemy import func, select

from app.core.security import create_pin_lookup, hash_pin
from app.core.audit import record_audit
from app.core.employee_security import lock_employee_writes
from app.db.session import SessionLocal
from app.models.employee import Employee


def main() -> None:
    """Reemplaza un PIN heredado sin mostrarlo ni guardarlo en el historial del shell."""
    name = input("Nombre exacto del empleado: ").strip()
    pin = getpass("Nuevo PIN de 6 dígitos: ")
    confirmation = getpass("Confirma el nuevo PIN: ")

    if len(pin) != 6 or not pin.isdigit():
        raise SystemExit("El PIN debe contener exactamente seis números.")
    if pin != confirmation:
        raise SystemExit("Los PIN no coinciden.")

    with SessionLocal() as db:
        lock_employee_writes(db)
        employee = db.scalar(select(Employee).where(func.lower(Employee.name) == name.lower()))
        if employee is None:
            raise SystemExit("No se encontró un empleado con ese nombre.")

        lookup = create_pin_lookup(pin)
        owner = db.scalar(select(Employee).where(Employee.pin_lookup == lookup, Employee.id != employee.id))
        if owner is not None:
            raise SystemExit("Ese PIN ya está asignado a otro empleado.")

        employee.pin_lookup = lookup
        employee.pin_hash = hash_pin(pin)
        employee.pin_revision += 1
        employee.token_version += 1
        record_audit(db, "employee.pin_changed", f"employees/{employee.id}",
                     details={"source": "local_cli"})
        db.commit()
        print(f"PIN actualizado correctamente para {employee.name}.")


if __name__ == "__main__":
    main()
