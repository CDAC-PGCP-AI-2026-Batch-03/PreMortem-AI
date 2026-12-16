"""SQLAlchemy models for GitHub Pull Requests and their revisions."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.github_repository import GitHubRepository


class PullRequest(Base):
    """Store the latest metadata for a GitHub Pull Request."""

    __tablename__ = "pull_requests"

    __table_args__ = (
        UniqueConstraint(
            "repository_id",
            "number",
            name="uq_pull_requests_repository_number",
        ),
        UniqueConstraint(
            "github_pull_request_id",
            name="uq_pull_requests_github_pull_request_id",
        ),
        Index("ix_pull_requests_repository_id", "repository_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    repository_id: Mapped[int] = mapped_column(
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        nullable=False,
    )

    github_pull_request_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)

    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    draft: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    html_url: Mapped[str] = mapped_column(String(500), nullable=False)

    author_login: Mapped[str] = mapped_column(String(255), nullable=False)
    author_github_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    base_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    base_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    base_label: Mapped[str | None] = mapped_column(String(511), nullable=True)

    head_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    head_label: Mapped[str | None] = mapped_column(String(511), nullable=True)

    github_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    github_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    merged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    additions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deletions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    changed_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    commits_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    repository: Mapped[GitHubRepository] = relationship()

    revisions: Mapped[list["PullRequestRevision"]] = relationship(
        back_populates="pull_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PullRequestRevision(Base):
    """Store a distinct code snapshot of a Pull Request."""

    __tablename__ = "pull_request_revisions"

    __table_args__ = (
        UniqueConstraint(
            "pull_request_id",
            "base_sha",
            "head_sha",
            name="uq_pull_request_revisions_shas",
        ),
        Index("ix_pull_request_revisions_pull_request_id", "pull_request_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    pull_request_id: Mapped[int] = mapped_column(
        ForeignKey("pull_requests.id", ondelete="CASCADE"),
        nullable=False,
    )

    base_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(40), nullable=False)

    expected_files_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    expected_commits_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    files_complete: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    commits_complete: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    pull_request: Mapped[PullRequest] = relationship(back_populates="revisions")

    files: Mapped[list["PullRequestFile"]] = relationship(
        back_populates="revision",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    commits: Mapped[list["PullRequestCommit"]] = relationship(
        back_populates="revision",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PullRequestFile(Base):
    """Store a file changed in a particular Pull Request revision."""

    __tablename__ = "pull_request_files"

    __table_args__ = (
        UniqueConstraint(
            "revision_id",
            "filename",
            name="uq_pull_request_files_revision_filename",
        ),
        Index("ix_pull_request_files_revision_id", "revision_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    revision_id: Mapped[int] = mapped_column(
        ForeignKey("pull_request_revisions.id", ondelete="CASCADE"),
        nullable=False,
    )

    filename: Mapped[str] = mapped_column(Text, nullable=False)
    previous_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)

    additions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deletions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    changes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    patch: Mapped[str | None] = mapped_column(Text, nullable=True)

    blob_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    contents_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    revision: Mapped[PullRequestRevision] = relationship(back_populates="files")


class PullRequestCommit(Base):
    """Store a commit associated with a particular Pull Request revision."""

    __tablename__ = "pull_request_commits"

    __table_args__ = (
        UniqueConstraint(
            "revision_id",
            "sha",
            name="uq_pull_request_commits_revision_sha",
        ),
        Index("ix_pull_request_commits_revision_id", "revision_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    revision_id: Mapped[int] = mapped_column(
        ForeignKey("pull_request_revisions.id", ondelete="CASCADE"),
        nullable=False,
    )

    sha: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    html_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    author_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    author_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    committer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    committer_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    committer_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    github_author_login: Mapped[str | None] = mapped_column(String(255), nullable=True)
    github_author_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    github_committer_login: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    github_committer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    revision: Mapped[PullRequestRevision] = relationship(back_populates="commits")
