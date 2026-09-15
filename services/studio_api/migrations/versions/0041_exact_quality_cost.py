"""store exact monetary quality observations"""
from alembic import op
import sqlalchemy as sa

revision = "0041_exact_quality_cost"
down_revision = "d971cdc2babf"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("quality_observations", sa.Column("decimal_value", sa.Numeric(20, 8), nullable=True))


def downgrade():
    op.drop_column("quality_observations", "decimal_value")
