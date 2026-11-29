import certifi
from sqlalchemy.engine import make_url

from app.config import normalize_database_url


def test_sni_url_gets_psycopg_driver_and_certifi_root():
    raw = (
        "postgresql://habits:p%40ss@db.example.com:5432/habits"
        "?sslmode=verify-full&sslnegotiation=direct&sslrootcert=system"
    )
    url = make_url(normalize_database_url(raw))
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "habits", "p@ss", "db.example.com", 5432, "habits"
    )
    assert url.query == {
        "sslmode": "verify-full",
        "sslnegotiation": "direct",
        "sslrootcert": certifi.where(),
    }


def test_postgres_alias_and_explicit_root_kept():
    url = make_url(normalize_database_url("postgres://u:p@h/db?sslrootcert=/etc/ca.pem"))
    assert url.drivername == "postgresql+psycopg"
    assert url.query == {"sslrootcert": "/etc/ca.pem"}


def test_other_urls_pass_through():
    for raw in ("sqlite:///./data/habits.db", "postgresql+psycopg://u:p@h:1/db"):
        assert normalize_database_url(raw) == raw
