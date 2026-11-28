"""Separa permisos generales en permisos independientes por ventana.

Revision ID: 0002
Revises: 0001
"""
import json
from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALL_WINDOW_PERMISSIONS = [
    "salon_mesas", "pedidos_comandas", "kds_cocina_barra", "caja_cobro", "takeout",
    "historial_ventas", "cancelaciones_mermas", "cierres_caja", "monitor_impresoras",
    "categorias_productos", "modificadores", "agotados", "zonas_mesas", "empleados",
    "permisos", "reportes", "configuracion",
]


def upgrade() -> None:
    """Migra permisos antiguos sin conceder automáticamente módulos adicionales."""
    connection = op.get_bind()
    rows = list(connection.exec_driver_sql("SELECT id, role, permissions FROM employees").mappings())
    legacy_mapping = {
        "mesas": "salon_mesas",
        "pedidos": "pedidos_comandas",
        "cocina": "kds_cocina_barra",
        "caja": "caja_cobro",
        "menu_productos": "categorias_productos",
        "empleados": "empleados",
        "reportes": "reportes",
        "configuracion": "configuracion",
    }
    for row in rows:
        current = row["permissions"] or []
        migrated = ALL_WINDOW_PERMISSIONS if row["role"] == "administrador" else sorted({legacy_mapping.get(item, item) for item in current if legacy_mapping.get(item, item) in ALL_WINDOW_PERMISSIONS})
        connection.exec_driver_sql(
            "UPDATE employees SET permissions = %s::jsonb WHERE id = %s",
            (json.dumps(migrated), row["id"]),
        )


def downgrade() -> None:
    """Agrupa nuevamente los permisos si se revierte esta migración."""
    connection = op.get_bind()
    rows = list(connection.exec_driver_sql("SELECT id, permissions FROM employees").mappings())
    reverse_mapping = {
        "salon_mesas": "mesas", "zonas_mesas": "configuracion",
        "pedidos_comandas": "pedidos", "takeout": "pedidos",
        "kds_cocina_barra": "cocina", "caja_cobro": "caja", "cierres_caja": "caja",
        "categorias_productos": "menu_productos", "modificadores": "menu_productos", "agotados": "menu_productos",
        "empleados": "empleados", "permisos": "empleados",
        "historial_ventas": "reportes", "cancelaciones_mermas": "reportes", "reportes": "reportes",
        "monitor_impresoras": "configuracion", "configuracion": "configuracion",
    }
    for row in rows:
        grouped = sorted({reverse_mapping[item] for item in (row["permissions"] or []) if item in reverse_mapping})
        connection.exec_driver_sql(
            "UPDATE employees SET permissions = %s::jsonb WHERE id = %s",
            (json.dumps(grouped), row["id"]),
        )
