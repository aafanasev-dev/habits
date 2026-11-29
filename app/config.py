import json
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    base_url: str = "http://localhost:8000"
    secret_key: str = "change-me"
    google_client_id: str = ""
    google_client_secret: str = ""
    # Optional override (tests, one-off scripts), read from DATABASE_URL. Normally empty:
    # the app builds its PostgreSQL URL from the credentials file below.
    database_url_override: str = Field("", alias="DATABASE_URL")
    db_credentials_file: str = "db-credentials.json"
    admin_emails: str = ""
    dev_login: bool = False

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return normalize_database_url(self.database_url_override)
        return database_url_from_credentials(self.credentials_path)

    @property
    def credentials_path(self) -> Path:
        path = Path(self.db_credentials_file)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    def is_admin(self, email: str | None) -> bool:
        return bool(email) and email.strip().lower() in self.admin_email_set

    @property
    def is_https(self) -> bool:
        return self.base_url.startswith("https://")


def normalize_database_url(raw: str) -> str:
    """Make a libpq-style PostgreSQL URL (e.g. the freeholdy `sni_url`) usable by the app.

    - `postgresql://` / `postgres://` would make SQLAlchemy pick psycopg2, which is not
      installed: switch the driver to psycopg (v3).
    - `sslrootcert=system` is not found by the libpq bundled in psycopg[binary]: point it
      at certifi's CA bundle instead.
    Any other URL (SQLite, an explicit driver) is returned unchanged.
    """
    from sqlalchemy.engine import make_url

    url = make_url(raw)
    if url.drivername not in ("postgresql", "postgres"):
        return raw
    url = url.set(drivername="postgresql+psycopg")
    if url.query.get("sslrootcert") == "system":
        import certifi

        url = url.update_query_dict({"sslrootcert": certifi.where()})
    return url.render_as_string(hide_password=False)


def database_url_from_credentials(path: Path) -> str:
    """Build a SQLAlchemy URL from a freeholdy postgresql credentials JSON file.

    The server is reached in SNI mode: TLS starts directly (sslnegotiation=direct, needs
    libpq 17+, which psycopg[binary] bundles) and the certificate is checked against
    certifi's CA bundle (libpq's sslrootcert=system does not find the system store in the
    bundled build).
    """
    import certifi
    from sqlalchemy.engine import URL

    if not path.is_file():
        raise RuntimeError(
            f"Database credentials file not found: {path}. "
            "Copy db-credentials.example.json to db-credentials.json and fill it in "
            "(or set DATABASE_URL)."
        )
    creds = json.loads(path.read_text())
    try:
        url = URL.create(
            "postgresql+psycopg",
            username=creds["user"],
            password=creds["password"],
            host=creds["host"],
            port=int(creds.get("sni_port") or creds.get("public_port") or 5432),
            database=creds["database"],
            query={
                "sslmode": "verify-full",
                "sslnegotiation": "direct",
                "sslrootcert": certifi.where(),
            },
        )
    except KeyError as exc:
        raise RuntimeError(f"{path} is missing the field {exc}") from None
    return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
