"""name github repository unique constraint

Revision ID: c95687fa2dad
Revises: 7d7fcb047095
Create Date: 2026-12-13 15:47:48.475005

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c95687fa2dad"
down_revision: str | Sequence[str] | None = "7d7fcb047095"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.drop_constraint(
        "github_repositories_github_repository_id_key",
        "github_repositories",
        type_="unique",
    )

    op.create_unique_constraint(
        "uq_github_repositories_github_repository_id",
        "github_repositories",
        ["github_repository_id"],
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        "uq_github_repositories_github_repository_id",
        "github_repositories",
        type_="unique",
    )

    op.create_unique_constraint(
        "github_repositories_github_repository_id_key",
        "github_repositories",
        ["github_repository_id"],
    )
