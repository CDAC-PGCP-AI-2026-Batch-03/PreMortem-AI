"""merge webhook and github repository migrations

Revision ID: 2b41c5eb4bf5
Revises: 403fcc55d498, c95687fa2dad
Create Date: 2026-12-14 23:36:36.233793

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "2b41c5eb4bf5"
down_revision: str | Sequence[str] | None = ("403fcc55d498", "c95687fa2dad")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
