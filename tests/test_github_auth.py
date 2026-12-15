"""Tests for GitHub App JWT authentication."""

from datetime import UTC, datetime
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.integrations.github.auth import generate_app_jwt


@pytest.fixture
def github_settings(tmp_path, monkeypatch):
    """Provide temporary GitHub App settings and an RSA private key."""

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    private_key_path = tmp_path / "github-app-private-key.pem"

    private_key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )

    settings = SimpleNamespace(
        github_app_id=6193110,
        github_private_key_path=private_key_path,
    )

    monkeypatch.setattr(
        "app.integrations.github.auth.get_settings",
        lambda: settings,
    )

    return settings, private_key


def test_generate_app_jwt_success(github_settings):
    """Verify a valid JWT is generated and signed with RS256."""

    settings, private_key = github_settings

    token = generate_app_jwt()

    public_key = private_key.public_key()

    decoded = jwt.decode(
        token,
        public_key,
        algorithms=["RS256"],
        issuer=str(settings.github_app_id),
    )

    assert decoded["iss"] == str(settings.github_app_id)
    assert "iat" in decoded
    assert "exp" in decoded


def test_generate_app_jwt_uses_expected_expiration(github_settings):
    """Verify JWT expiration is approximately eight minutes."""

    _, private_key = github_settings

    token = generate_app_jwt()

    decoded = jwt.decode(
        token,
        private_key.public_key(),
        algorithms=["RS256"],
        options={"verify_exp": False},
    )

    lifetime = decoded["exp"] - decoded["iat"]

    # iat is intentionally set 60 seconds in the past.
    assert lifetime == 9 * 60


def test_generate_app_jwt_uses_clock_skew_buffer(github_settings):
    """Verify issued-at time is shifted 60 seconds into the past."""

    _, private_key = github_settings

    before_generation = int(datetime.now(UTC).timestamp())

    token = generate_app_jwt()

    after_generation = int(datetime.now(UTC).timestamp())

    decoded = jwt.decode(
        token,
        private_key.public_key(),
        algorithms=["RS256"],
        options={
            "verify_exp": False,
            "verify_iat": False,
        },
    )

    assert before_generation - 60 <= decoded["iat"] <= after_generation - 60


def test_generate_app_jwt_missing_app_id(monkeypatch):
    """Verify missing GitHub App ID raises a configuration error."""

    settings = SimpleNamespace(
        github_app_id=None,
        github_private_key_path=None,
    )

    monkeypatch.setattr(
        "app.integrations.github.auth.get_settings",
        lambda: settings,
    )

    with pytest.raises(ValueError, match="GITHUB_APP_ID"):
        generate_app_jwt()


def test_generate_app_jwt_missing_private_key_path(monkeypatch):
    """Verify missing private key path raises a configuration error."""

    settings = SimpleNamespace(
        github_app_id=6193110,
        github_private_key_path=None,
    )

    monkeypatch.setattr(
        "app.integrations.github.auth.get_settings",
        lambda: settings,
    )

    with pytest.raises(ValueError, match="GITHUB_PRIVATE_KEY_PATH"):
        generate_app_jwt()


def test_generate_app_jwt_private_key_file_not_found(
    tmp_path,
    monkeypatch,
):
    """Verify a nonexistent private key file raises FileNotFoundError."""

    settings = SimpleNamespace(
        github_app_id=6193110,
        github_private_key_path=tmp_path / "missing-private-key.pem",
    )

    monkeypatch.setattr(
        "app.integrations.github.auth.get_settings",
        lambda: settings,
    )

    with pytest.raises(FileNotFoundError, match="GitHub App private key not found"):
        generate_app_jwt()
