"""add default sick leave type and balances

Revision ID: e9f1c2a8b7d4
Revises: fa65d1d38e37
"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "e9f1c2a8b7d4"
down_revision: Union[str, Sequence[str], None] = "fa65d1d38e37"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_SICK_LEAVE_DAYS = 10


def upgrade() -> None:
    connection = op.get_bind()
    tenant_ids = connection.execute(sa.text("SELECT id FROM tenants")).scalars().all()

    for tenant_id in tenant_ids:
        connection.execute(
            sa.text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant_id)},
        )
        leave_type = connection.execute(
            sa.text(
                """
                SELECT id, days_per_year
                FROM leave_types
                WHERE tenant_id = :tenant_id AND lower(name) = 'sick leave'
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id},
        ).first()

        if leave_type is None:
            leave_type_id = uuid.uuid4()
            days_per_year = DEFAULT_SICK_LEAVE_DAYS
            connection.execute(
                sa.text(
                    """
                    INSERT INTO leave_types (id, tenant_id, name, days_per_year)
                    VALUES (:id, :tenant_id, 'Sick Leave', :days_per_year)
                    """
                ),
                {
                    "id": leave_type_id,
                    "tenant_id": tenant_id,
                    "days_per_year": days_per_year,
                },
            )
        else:
            leave_type_id, days_per_year = leave_type

        user_ids = connection.execute(
            sa.text("SELECT id FROM users WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalars().all()
        for user_id in user_ids:
            has_balance = connection.scalar(
                sa.text(
                    """
                    SELECT id FROM leave_balances
                    WHERE user_id = :user_id AND leave_type_id = :leave_type_id
                    LIMIT 1
                    """
                ),
                {"user_id": user_id, "leave_type_id": leave_type_id},
            )
            if has_balance is None:
                connection.execute(
                    sa.text(
                        """
                        INSERT INTO leave_balances
                            (id, tenant_id, user_id, leave_type_id, remaining_days)
                        VALUES (:id, :tenant_id, :user_id, :leave_type_id, :days)
                        """
                    ),
                    {
                        "id": uuid.uuid4(),
                        "tenant_id": tenant_id,
                        "user_id": user_id,
                        "leave_type_id": leave_type_id,
                        "days": days_per_year,
                    },
                )


def downgrade() -> None:
    # Keep tenant leave types and balances; they may have been used after upgrade.
    pass
