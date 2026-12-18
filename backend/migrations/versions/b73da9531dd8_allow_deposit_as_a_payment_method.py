"""allow deposit as a payment method

Revision ID: b73da9531dd8
Revises: 0e1e28a04a9b
Create Date: 2026-10-19 07:47:21.649574

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b73da9531dd8'
down_revision = '0e1e28a04a9b'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("rent_payments") as batch_op:
        batch_op.drop_constraint("ck_payments_method", type_="check")
        batch_op.create_check_constraint(
            "ck_payments_method", "method IN ('cash','upi','bank','cheque','deposit')")


def downgrade():
    with op.batch_alter_table("rent_payments") as batch_op:
        batch_op.drop_constraint("ck_payments_method", type_="check")
        batch_op.create_check_constraint(
            "ck_payments_method", "method IN ('cash','upi','bank','cheque')")
