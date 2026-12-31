"""keyed lookup hashes

SAP IDs and vehicle numbers are short enough to guess, so a plain SHA-256 of them can be reversed.
This turns each stored hash into the keyed one that app.core.security.keyed_hash makes.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-31 12:10:00.000000

"""

import hashlib
import hmac
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROFILES = sa.table("student_profiles", sa.column("id"), sa.column("sap_id_hash"))
VEHICLES = sa.table("vehicles", sa.column("id"), sa.column("reg_number_hash"))


def upgrade() -> None:
    """Upgrade schema."""
    key = get_settings().LOOKUP_HASH_KEY.encode()
    bind = op.get_bind()
    for table, hash_column in ((PROFILES, PROFILES.c.sap_id_hash), (VEHICLES, VEHICLES.c.reg_number_hash)):
        for row_id, plain_hash in bind.execute(sa.select(table.c.id, hash_column)).all():
            keyed = hmac.new(key, plain_hash.encode(), hashlib.sha256).hexdigest()
            bind.execute(sa.update(table).where(table.c.id == row_id).values({hash_column.name: keyed}))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    if any(bind.execute(sa.select(sa.func.count()).select_from(t)).scalar() for t in (PROFILES, VEHICLES)):
        raise RuntimeError("Keyed hashes cannot be turned back into plain ones. Restore a backup from before 0004.")
