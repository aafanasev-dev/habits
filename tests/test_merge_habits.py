"""scripts/merge_habits.py on data shaped like production."""
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import engine
from scripts import merge_habits as mh

D = date(2026, 12, 1)


def habit(client, name, tags=(), glow=None, desc="", picto="icon:bottle", alias=None):
    r = client.post("/api/habits", json={"name": name, "description": desc, "pictogram": picto, "tags": list(tags),
                                         "levels": [{"alias": alias, "glow_color": glow}]})
    assert r.status_code == 201, r.text
    return r.json()


def entry(client, h, day, status="done"):
    r = client.post("/api/entries", json={"habit_id": h["id"], "date": (D + timedelta(days=day)).isoformat(), "status": "planned"})
    assert r.status_code == 201, r.text
    e = r.json()
    if status == "done":
        client.post(f"/api/entries/{e['id']}/approve")
    elif status == "missed":
        client.post(f"/api/entries/{e['id']}/miss")
    return e


@pytest.fixture
def prod_like(alice):
    h = {
        "drinkic": habit(alice, "Drinkic", ["Fine"], None, "1-2 doze", alias="Lite"),
        "drink": habit(alice, "Drink", ["Bad"], "#fdd835", "Feel drunk", alias="Medium"),
        "party": habit(alice, "Drink party", ["Bad"], "#cc5f00", "Continious drinking", alias="High"),
        "alko": habit(alice, "Alkoholism", ["Bad"], "#ff0000", "Vomit", alias="Huge"),
        "sex_try": habit(alice, "Sex attempt", ["Fine"], None, "not finished", picto="icon:heart"),
        "sex": habit(alice, "Sex", ["Goal", "Fine"], "#cc5f00", "double pleasure", picto="icon:heart", alias="High"),
        "kafic": habit(alice, "Kafic", [], None, "couple caps", picto="icon:coffee", alias="Lite"),
        "study": habit(alice, "Study", ["Routine"], None, "", picto="icon:book"),
    }
    alice.delete(f"/api/habits/{h['kafic']['id']}")  # archived, like production
    entry(alice, h["drinkic"], 3, "missed"); entry(alice, h["drink"], 3, "done")   # clash: keep Drink
    entry(alice, h["drinkic"], 8, "done"); entry(alice, h["drink"], 8, "done")     # clash: keep Drink (higher)
    entry(alice, h["drinkic"], 2, "done"); entry(alice, h["party"], 7, "done")
    entry(alice, h["sex_try"], 0, "done"); entry(alice, h["sex"], 1, "done")
    entry(alice, h["study"], 0, "done")
    return h


def groups(h):
    return [("Alko", [h["drinkic"]["id"], h["drink"]["id"], h["party"]["id"], h["alko"]["id"]]),
            ("Sex", [h["sex_try"]["id"], h["sex"]["id"]])]


def test_merge_like_production(alice, prod_like):
    h = prod_like
    with engine.connect() as conn, conn.begin():
        report = mh.run(conn, groups(h), [h["kafic"]["id"]])
    text_report = "\n".join(report)
    assert "entries before: 9" in text_report and "entries after: 7" in text_report

    habits = {x["name"]: x for x in alice.get("/api/habits", params={"include_archived": True}).json()}
    assert set(habits) == {"Alko", "Sex", "Study"}  # Kafic deleted, sources merged
    alko = habits["Alko"]
    assert alko["id"] == h["drinkic"]["id"]  # no habit named Alko: the first id is kept and renamed
    assert alko["description"] == "" and alko["tags"] == []
    assert [(lv["alias"], lv["glow_color"], lv["tags"], lv["description"]) for lv in alko["levels"]] == [
        ("Drinkic", None, ["Fine"], "1-2 doze"),
        ("Drink", "#fdd835", ["Bad"], "Feel drunk"),
        ("Drink party", "#cc5f00", ["Bad"], "Continious drinking"),
        ("Alkoholism", "#ff0000", ["Bad"], "Vomit"),
    ]
    sex = habits["Sex"]
    assert sex["id"] == h["sex"]["id"]  # the habit already named Sex is kept
    assert sex["tags"] == ["Fine"]
    assert [(lv["alias"], lv["tags"]) for lv in sex["levels"]] == [("Sex attempt", []), ("Sex", ["Goal"])]

    entries = alice.get("/api/entries", params={"from": D.isoformat(), "to": (D + timedelta(days=30)).isoformat()}).json()
    alko_entries = {e["date"]: e for e in entries if e["habit_id"] == alko["id"]}
    drink_level = alko["levels"][1]["id"]
    for day in (3, 8):  # both clashes resolved to the Drink level, done
        e = alko_entries[(D + timedelta(days=day)).isoformat()]
        assert (e["level_id"], e["state"]) == (drink_level, "done")
    assert len(alko_entries) == 4
    assert alice.get("/api/tags").json() == ["Bad", "Fine", "Goal", "Routine"]
    # The merged habit still works in the app.
    assert alice.get("/").status_code == 200 and alice.get("/stats").status_code == 200


def test_dry_run_changes_nothing(alice, prod_like, monkeypatch, capsys):
    h = prod_like
    before = alice.get("/api/habits", params={"include_archived": True}).json()
    monkeypatch.setattr(mh, "database_url", lambda: engine.url.render_as_string(hide_password=False))
    args = [x for name, ids in groups(h) for x in ("--merge", f"{name}={','.join(map(str, ids))}")]
    assert mh.main(args + ["--delete", str(h["kafic"]["id"])]) == 0
    assert "DRY RUN" in capsys.readouterr().out
    assert alice.get("/api/habits", params={"include_archived": True}).json() == before


def test_checks_abort_without_changes(alice, bob, prod_like, monkeypatch, capsys):
    h = prod_like
    before = alice.get("/api/habits", params={"include_archived": True}).json()
    monkeypatch.setattr(mh, "database_url", lambda: engine.url.render_as_string(hide_password=False))
    bobs = habit(bob, "Bob's")
    multi = alice.post("/api/habits", json={"name": "Multi", "levels": [{}, {}]}).json()
    cases = [
        ["--merge", f"X={h['drink']['id']},{bobs['id']}"],                 # different users
        ["--merge", f"X={h['drink']['id']},{multi['id']}"],                # source with 2 levels
        ["--merge", f"Study={h['drink']['id']},{h['party']['id']}"],       # name taken by another habit
        ["--merge", f"X={h['drink']['id']},99999"],                        # missing habit
        ["--delete", str(h["study"]["id"])],                               # has entries
        ["--merge", f"X={h['drink']['id']},{h['party']['id']}", "--delete", str(h["drink"]["id"])],  # id twice
    ]
    for args in cases:
        assert mh.main(args + ["--apply"]) == 1, args
        assert "ABORTED" in capsys.readouterr().err
    after = alice.get("/api/habits", params={"include_archived": True}).json()
    assert [x for x in after if x["name"] != "Multi"] == before
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM entries")).scalar() == 9
