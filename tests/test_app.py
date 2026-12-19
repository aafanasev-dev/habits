from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import pictograms
from app.main import app

TODAY = datetime.now(timezone.utc).date()  # no tz cookie in tests -> server uses UTC
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)


def make_habit(client, **kw):
    body = {"name": "Run", "pictogram": "circle:red", **kw}
    r = client.post("/api/habits", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_healthz():
    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_pages_require_login():
    c = TestClient(app)
    assert c.get("/", follow_redirects=False).headers["location"] == "/login"
    assert c.get("/api/habits").status_code == 401
    assert c.get("/login").status_code == 200


def test_pages_render(alice):
    h = make_habit(alice, levels=[{"alias": "heavy", "glow_color": "#FF0000"}])
    alice.post("/api/entries", json={"habit_id": h["id"], "date": YESTERDAY.isoformat(), "status": "planned"})
    for path in ("/", "/habits", "/stats", f"/?month={TODAY:%Y-%m}", "/?month=garbage"):
        r = alice.get(path)
        assert r.status_code == 200, path
    page = alice.get("/").text
    assert "Needs approval" in page
    assert "--glow:#ff0000" in page


NEW_ICONS = {"cap", "can", "coffee", "car", "plane", "friends", "workbook", "cleaning", "washer",
             "money", "atm", "house", "tea", "champagne"}


def test_pictogram_catalogue(alice):
    cat = alice.get("/api/pictograms").json()
    icons = {i["form"] for i in cat["icons"]}
    assert icons == {f"icon:{n}" for n in
                     {"heart", "bottle", "dumbbell", "beach", "computer", "book", "bed"} | NEW_ICONS}
    assert len(cat["shapes"]) == len(pictograms.SHAPES) == 10
    assert len(cat["colors"]) == len(pictograms.COLORS) == 10
    # Every icon has its own original color, and none is gray (it would look like "planned").
    assert len({i["hex"] for i in cat["icons"]}) >= len(icons) - 4
    assert all(i["hex"] != pictograms.COLORS["gray"] for i in cat["icons"])


def test_pictogram_keys():
    for good in ("icon:car", "icon:car:red", "icon:workbook:purple", "circle:red", "icon:heart"):
        assert pictograms.is_valid(good), good
    for bad in ("blob:red", "icon:nope", "icon:", "icon", "circle:", "circle",
                "icon:car:nope", "icon:car:red:x", "circle:red:x"):
        assert not pictograms.is_valid(bad), bad
    assert pictograms.make_key("icon:car", None) == "icon:car"
    assert pictograms.make_key("icon:car", "red") == "icon:car:red"
    assert pictograms.make_key("circle", None) == "circle:blue"
    for key in ("icon:car", "icon:car:red", "star:pink"):
        assert pictograms.make_key(*pictograms.split_key(key)) == key


def test_habit_with_recolored_icon(alice):
    for bad in ("blob:red", "icon:nope", "icon:car:nope", "icon:car:red:x"):
        assert alice.post("/api/habits", json={"name": "x", "pictogram": bad}).status_code == 422, bad
    h = make_habit(alice, name="Notes", pictogram="icon:workbook:purple")
    assert h["pictogram"] == "icon:workbook:purple"
    assert alice.post("/api/habits", json={"name": "Sleep", "pictogram": "icon:bed"}).status_code == 201
    page = alice.get("/habits").text
    assert "color:#8e24aa" in page  # the recolored workbook in the list


def test_icon_render_colors_and_glow():
    svg = str(pictograms.render("icon:book", "pending", "#ff0000"))
    assert 'fill="currentColor"' in svg and "color:#8e24aa" in svg
    assert "--glow:#ff0000" in svg and "pending" in svg and "glow" in svg
    assert "color:#e53935" in str(pictograms.render("icon:car:red"))
    assert "color:#1e88e5" in str(pictograms.render("icon:car"))  # car's original color
    # Unknown key falls back to the default pictogram instead of crashing.
    assert "color:#1e88e5" in str(pictograms.render("icon:nope"))


def test_habits_page_picker(alice):
    page = alice.get("/habits").text
    assert page.count('class="picker-item"') == len(pictograms.ICONS) + len(pictograms.SHAPES)
    assert page.count('class="swatch-option"') == len(pictograms.COLORS) + 1  # + Original
    assert 'id="color-panel"' in page
    # "Your habits" comes before the form.
    assert page.index("Your habits") < page.index('id="habit-form"')


def test_theme_toggle_on_every_page(alice):
    assert 'id="theme-toggle"' in alice.get("/").text
    from fastapi.testclient import TestClient
    from app.main import app
    assert 'id="theme-toggle"' in TestClient(app).get("/login").text


def test_calendar_popup_data_is_escaped(alice):
    h = make_habit(alice, name="Read <i>", description="20 pages <b>daily</b>", pictogram="icon:book")
    alice.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat()})
    page = alice.get("/").text
    assert 'class="picto-tip"' in page
    assert 'data-desc="20 pages &lt;b&gt;daily&lt;/b&gt;"' in page
    assert 'data-name="Read &lt;i&gt;"' in page
    assert "<b>daily</b>" not in page  # also escaped inside the JSON blob


def test_habit_levels_crud(alice):
    h = make_habit(alice)
    assert len(h["levels"]) == 1 and h["levels"][0] == {"id": h["levels"][0]["id"], "alias": None, "glow_color": None, "points": None, "description": None, "tags": []}
    assert alice.post("/api/habits", json={"name": "bad", "levels": [{"glow_color": "red"}]}).status_code == 422
    assert alice.post("/api/habits", json={"name": "bad", "levels": []}).status_code == 422
    assert alice.post("/api/habits", json={"name": "bad", "levels": [{}] * 11}).status_code == 422
    assert alice.post("/api/habits", json={"name": "bad", "levels": [{"points": 5000}]}).status_code == 422

    first = h["levels"][0]["id"]
    r = alice.patch(f"/api/habits/{h['id']}", json={"levels": [
        {"id": first, "alias": "  jog  3 km ", "glow_color": "#00FF00", "points": 1},
        {"alias": "run 10 km", "glow_color": None, "points": 5},
    ]})
    assert r.status_code == 200, r.text
    levels = r.json()["levels"]
    assert [(lv["alias"], lv["glow_color"], lv["points"]) for lv in levels] == [
        ("jog 3 km", "#00ff00", 1), ("run 10 km", None, 5)]
    assert levels[0]["id"] == first
    # Reorder: the list order is the level order.
    r = alice.patch(f"/api/habits/{h['id']}", json={"levels": [levels[1], levels[0]]})
    assert [lv["alias"] for lv in r.json()["levels"]] == ["run 10 km", "jog 3 km"]
    # Removing an unused level works; a patch without "levels" keeps them.
    assert len(alice.patch(f"/api/habits/{h['id']}", json={"levels": [levels[0]]}).json()["levels"]) == 1
    assert len(alice.patch(f"/api/habits/{h['id']}", json={"name": "Jog"}).json()["levels"]) == 1


def test_used_level_cannot_be_removed(alice):
    h = make_habit(alice, levels=[{"alias": "small"}, {"alias": "Huge"}])
    small, huge = h["levels"]
    alice.post("/api/entries", json={"habit_id": h["id"], "level_id": huge["id"], "date": YESTERDAY.isoformat()})
    r = alice.patch(f"/api/habits/{h['id']}", json={"levels": [small]})
    assert r.status_code == 400 and "Huge" in r.json()["detail"]
    assert len(alice.get("/api/habits").json()[0]["levels"]) == 2  # nothing changed
    # New habits can't grab existing level ids.
    assert alice.post("/api/habits", json={"name": "x", "levels": [{"id": small["id"]}]}).status_code == 400


def test_entry_levels(alice):
    h = make_habit(alice, levels=[{"alias": "L1", "points": 1}, {"alias": "L2", "points": 3}, {"alias": "L3", "points": 10}])
    l1, l2, l3 = (lv["id"] for lv in h["levels"])
    other = make_habit(alice, name="Other")
    # Default: the first level.
    e = alice.post("/api/entries", json={"habit_id": h["id"], "date": YESTERDAY.isoformat(), "status": "planned"}).json()
    assert e["level_id"] == l1
    # Plan with a level, change it, then approve as another level.
    e2 = alice.post("/api/entries", json={"habit_id": h["id"], "level_id": l2, "date": TOMORROW.isoformat()}).json()
    assert e2["level_id"] == l2 and e2["state"] == "planned"
    assert alice.patch(f"/api/entries/{e2['id']}", json={"level_id": l1}).json()["level_id"] == l1
    r = alice.post(f"/api/entries/{e['id']}/approve", json={"level_id": l3})
    assert r.status_code == 200 and r.json()["state"] == "done" and r.json()["level_id"] == l3
    # Approving without a body keeps the level.
    alice.post(f"/api/entries/{e['id']}/reset")
    assert alice.post(f"/api/entries/{e['id']}/approve").json()["level_id"] == l3
    # Levels of another habit are refused.
    foreign = other["levels"][0]["id"]
    assert alice.patch(f"/api/entries/{e['id']}", json={"level_id": foreign}).status_code == 400
    assert alice.post(f"/api/entries/{e['id']}/approve", json={"level_id": foreign}).status_code == 400
    assert alice.post("/api/entries", json={"habit_id": h["id"], "level_id": foreign, "date": TODAY.isoformat()}).status_code == 400


def test_calendar_glow_comes_from_entry_level(alice):
    h = make_habit(alice, levels=[{"alias": "lite", "glow_color": "#111111"}, {"alias": "huge", "glow_color": "#ee0000", "points": 7}])
    alice.post("/api/entries", json={"habit_id": h["id"], "level_id": h["levels"][1]["id"], "date": YESTERDAY.isoformat(), "status": "done"})
    page = alice.get(f"/?month={YESTERDAY:%Y-%m}").text
    assert "--glow:#ee0000" in page
    assert 'data-level="huge · +7 pts"' in page


def test_habit_archive_hides_but_keeps_entries(alice):
    h = make_habit(alice)
    alice.post("/api/entries", json={"habit_id": h["id"], "date": YESTERDAY.isoformat()})
    assert alice.delete(f"/api/habits/{h['id']}").status_code == 204
    assert alice.get("/api/habits").json() == []
    assert len(alice.get("/api/habits", params={"include_archived": True}).json()) == 1
    entries = alice.get("/api/entries", params={"from": YESTERDAY, "to": TODAY}).json()
    assert len(entries) == 1
    r = alice.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat()})
    assert r.status_code == 400


def test_entry_states_and_date_rules(alice):
    h = make_habit(alice)
    # Future: defaults to planned, cannot be done.
    fut = alice.post("/api/entries", json={"habit_id": h["id"], "date": TOMORROW.isoformat()})
    assert fut.json()["state"] == "planned"
    bad = alice.post("/api/entries", json={"habit_id": h["id"], "date": (TOMORROW + timedelta(days=1)).isoformat(), "status": "done"})
    assert bad.status_code == 400
    assert alice.post(f"/api/entries/{fut.json()['id']}/approve").status_code == 400

    # Past/today: default is done (logging something that happened).
    logged = alice.post("/api/entries", json={"habit_id": h["id"], "date": YESTERDAY.isoformat()})
    assert logged.json()["state"] == "done"

    # Planned for today -> pending until approved.
    planned = alice.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat(), "status": "planned"}).json()
    assert planned["state"] == "pending"
    assert alice.post(f"/api/entries/{planned['id']}/approve").json()["state"] == "done"
    assert alice.post(f"/api/entries/{planned['id']}/miss").json()["state"] == "missed"
    assert alice.post(f"/api/entries/{planned['id']}/reset").json()["state"] == "pending"

    # Same habit twice on one day.
    dup = alice.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat()})
    assert dup.status_code == 409

    assert alice.delete(f"/api/entries/{planned['id']}").status_code == 204


def test_users_are_isolated(alice, bob):
    h = make_habit(alice)
    e = alice.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat()}).json()

    assert bob.get("/api/habits").json() == []
    assert bob.get("/api/entries", params={"from": TODAY, "to": TODAY}).json() == []
    assert bob.patch(f"/api/habits/{h['id']}", json={"name": "hacked"}).status_code == 404
    assert bob.post(f"/api/entries/{e['id']}/miss").status_code == 404
    assert bob.post("/api/entries", json={"habit_id": h["id"], "date": TODAY.isoformat()}).status_code == 404
    # Bob cannot take over Alice's level in his own habit.
    mine = make_habit(bob, name="mine")
    r = bob.patch(f"/api/habits/{mine['id']}", json={"levels": [{"id": h["levels"][0]["id"]}]})
    assert r.status_code == 404


def test_timezone_cookie_changes_today(alice):
    h = make_habit(alice)
    # Pacific/Kiritimati is UTC+14: its "today" is at or ahead of UTC's.
    alice.cookies.set("tz", "Pacific/Kiritimati")
    kiri_today = datetime.now(timezone(timedelta(hours=14))).date()
    r = alice.post("/api/entries", json={"habit_id": h["id"], "date": kiri_today.isoformat(), "status": "done"})
    assert r.status_code == 201
    alice.cookies.set("tz", "Not/AZone")
    assert alice.get("/").status_code == 200


def test_dev_login_disabled_returns_404(monkeypatch):
    from app import auth
    monkeypatch.setattr(auth.settings, "dev_login", False)
    assert TestClient(app).get("/auth/dev").status_code == 404




def test_habits_page_days_since_last_done(alice):
    import re

    def add(h, day, status):
        r = alice.post("/api/entries", json={"habit_id": h["id"], "date": day.isoformat(), "status": status})
        assert r.status_code == 201, r.text

    make_habit(alice, name="Alpha")  # no entries
    b = make_habit(alice, name="Bravo")
    add(b, TODAY - timedelta(days=3), "done")
    add(b, YESTERDAY, "done")
    c = make_habit(alice, name="Charlie")
    add(c, TODAY, "done")
    d = make_habit(alice, name="Delta")
    add(d, YESTERDAY, "planned")  # pending, not done
    add(d, TOMORROW, "planned")
    e = make_habit(alice, name="Echo")
    add(e, TODAY - timedelta(days=5), "done")

    page = alice.get("/habits").text
    since = dict(re.findall(r"<strong>(\w+)</strong>.*?Last done: ([^<]+)</div>", page, re.S))
    assert since == {
        "Alpha": "Never",
        "Bravo": "1 day ago",
        "Charlie": "Today",
        "Delta": "Never",
        "Echo": "5 days ago",
    }


# ---------- Tags ----------

def test_habit_tags_cleaned_and_shared(alice, bob):
    h1 = make_habit(alice, tags=["Health", " health ", "", "morning"])
    assert h1["tags"] == ["Health", "morning"]
    h2 = make_habit(alice, name="Swim", tags=["HEALTH"])
    assert h2["tags"] == ["Health"]  # reuses the existing tag and its spelling
    assert alice.get("/api/tags").json() == ["Health", "morning"]
    assert make_habit(alice, name="Read")["tags"] == []

    b = make_habit(bob, tags=["health"])
    assert b["tags"] == ["health"]
    assert bob.get("/api/tags").json() == ["health"]
    assert alice.get("/api/tags").json() == ["Health", "morning"]


def test_habit_tags_patch_and_cleanup(alice):
    h = make_habit(alice, tags=["a", "b"])
    r = alice.patch(f"/api/habits/{h['id']}", json={"tags": ["b", "c"]})
    assert r.status_code == 200, r.text
    assert r.json()["tags"] == ["b", "c"]
    assert alice.get("/api/tags").json() == ["b", "c"]  # "a" is gone: no habit uses it
    # A patch without "tags" leaves them alone.
    assert alice.patch(f"/api/habits/{h['id']}", json={"name": "Jog"}).json()["tags"] == ["b", "c"]
    assert alice.patch(f"/api/habits/{h['id']}", json={"tags": []}).json()["tags"] == []
    assert alice.get("/api/tags").json() == []
    # Archived habits keep their tags.
    alice.patch(f"/api/habits/{h['id']}", json={"tags": ["x"]})
    alice.delete(f"/api/habits/{h['id']}")
    assert alice.get("/api/tags").json() == ["x"]


def test_habit_tags_validation(alice):
    r = alice.post("/api/habits", json={"name": "Run", "tags": ["x" * 51]})
    assert r.status_code == 422
    r = alice.post("/api/habits", json={"name": "Run", "tags": [f"t{i}" for i in range(21)]})
    assert r.status_code == 422


def test_tag_panel_and_data_tags_render(alice):
    h = make_habit(alice, tags=["sport"])
    make_habit(alice, name="Read")
    alice.post("/api/entries", json={"habit_id": h["id"], "date": YESTERDAY.isoformat(), "status": "planned"})
    for path in ("/", "/habits"):
        page = alice.get(path).text
        assert 'id="tag-panel"' in page, path
        assert 'data-tag="sport"' in page, path
        assert "data-tags='[\"sport\"]'" in page, path
        assert "tagfilter.js" in page, path


def test_no_tag_panel_without_tags(alice):
    make_habit(alice)
    assert 'id="tag-panel"' not in alice.get("/").text


def test_missed_pictogram_is_crossed():
    missed = str(pictograms.render("circle:blue", "missed"))
    assert "miss-x" in missed and "#e53935" in missed and 'stroke="#000"' in missed
    assert "miss-x" not in str(pictograms.render("circle:blue", "done"))


def test_habits_page_editor_hidden_behind_add_button(alice):
    make_habit(alice)
    page = alice.get("/habits").text
    assert 'id="add-habit"' in page
    assert '<div class="habit-editor" id="habit-editor" hidden>' in page
    assert "habits-form-card" not in page
    # The editor sits above the list.
    assert page.index('id="habit-editor"') < page.index('id="habit-list"')


def test_static_urls_are_versioned(alice):
    """Static links carry a content hash so browsers never mix new HTML with cached old JS."""
    import hashlib
    import re
    from pathlib import Path

    page = alice.get("/habits").text
    for name in ("app.css", "app.js", "habits.js", "tagfilter.js"):
        digest = hashlib.sha256((Path("app/static") / name).read_bytes()).hexdigest()[:10]
        assert f"/static/{name}?v={digest}" in page, name
    assert not re.search(r'/static/[\w.]+\.(js|css)"', page)  # no unversioned links left
    assert alice.get(f"/static/habits.js?v=whatever").status_code == 200


# ---------- Stats ----------

def test_levels_page_redirects_and_nav_has_stats(alice):
    r = alice.get("/levels", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/habits"
    page = alice.get("/habits").text
    assert 'href="/stats"' in page and 'href="/levels"' not in page


def test_stats_week_and_month(alice):
    from app.routers.pages import _period_bounds

    week_start, _ = _period_bounds("week", TODAY)
    month_start, _ = _period_bounds("month", TODAY)
    h = make_habit(alice, name="Run", levels=[{"alias": "jog", "points": 2}, {"alias": "race", "points": 10}])
    plain = make_habit(alice, name="Read")
    jog, race = (lv["id"] for lv in h["levels"])

    def add(habit_id, d, level=None, status="done"):
        body = {"habit_id": habit_id, "date": d.isoformat(), "status": "planned" if d > TODAY else status}
        if level:
            body["level_id"] = level
        return alice.post("/api/entries", json=body).json()

    add(h["id"], week_start, jog)
    if week_start + timedelta(days=1) <= TODAY:
        add(h["id"], week_start + timedelta(days=1), race)
        week_points = 12
    else:  # today is Monday: one done entry this week
        week_points = 2
    missed = add(plain["id"], TODAY, status="planned")
    alice.post(f"/api/entries/{missed['id']}/miss")
    add(h["id"], TOMORROW, race)  # future: ignored by stats
    # Previous week: one race.
    add(h["id"], week_start - timedelta(days=3), race)

    page = alice.get("/stats").text
    assert 'id="total-points">' + str(week_points) + "<" in page
    assert 'id="prev-points">10<' in page
    assert ">jog<" in page and ">race<" in page  # per-level rows of the multi-level habit
    assert "Read" in page  # the missed habit is listed too

    r = alice.get("/stats", params={"period": "month", "date": TODAY.isoformat()})
    assert r.status_code == 200
    assert TODAY.strftime("%B %Y") in r.text
    # Garbage parameters fall back to the current week.
    assert alice.get("/stats", params={"period": "year", "date": "nope"}).status_code == 200


def test_stats_empty(alice):
    page = alice.get("/stats").text
    assert "Nothing reported" in page
    assert "Total points" not in page  # no habit has points


# ---------- Level descriptions and level tags ----------

def test_level_description_and_tags(alice):
    h = make_habit(alice, name="Alko", tags=["Bad"], levels=[
        {"alias": "Drinkic", "description": "  1-2 doze ", "tags": ["Fine", "fine"]},
        {"alias": "Drink", "description": "", "tags": ["Party", "bad"]},  # "bad" = the habit's Bad tag
    ])
    lite, drink = h["levels"]
    assert (lite["description"], lite["tags"]) == ("1-2 doze", ["Fine"])
    assert (drink["description"], drink["tags"]) == (None, ["Bad", "Party"])
    assert alice.get("/api/tags").json() == ["Bad", "Fine", "Party"]  # one "Bad" row, shared

    # A new tag used by the habit and a level in the same save is created once.
    r = alice.patch(f"/api/habits/{h['id']}", json={"tags": ["Bad", "New"], "levels": [
        {**lite, "tags": ["New"]}, {**drink, "tags": []}]})
    assert r.status_code == 200, r.text
    assert alice.get("/api/tags").json() == ["Bad", "New"]  # Fine and Party were dropped: unused

    # A tag used only by a level is kept.
    alice.patch(f"/api/habits/{h['id']}", json={"tags": []})
    assert alice.get("/api/tags").json() == ["New"]
    assert alice.post("/api/habits", json={"name": "x", "levels": [{"description": "d" * 2001}]}).status_code == 422


def test_tag_filter_uses_level_tags(alice):
    h = make_habit(alice, name="Alko", tags=["Bad"], levels=[
        {"alias": "Drinkic", "tags": ["Fine"], "description": "1-2 doze"}, {"alias": "Drink"}])
    lite, drink = (lv["id"] for lv in h["levels"])
    alice.post("/api/entries", json={"habit_id": h["id"], "level_id": lite, "date": YESTERDAY.isoformat(), "status": "done"})
    alice.post("/api/entries", json={"habit_id": h["id"], "level_id": drink, "date": TODAY.isoformat(), "status": "done"})
    cal = alice.get(f"/?month={YESTERDAY:%Y-%m}").text
    if YESTERDAY.month == TODAY.month:
        assert "data-tags='[\"Bad\", \"Fine\"]'" in cal  # the Drinkic entry: habit + level tags
        assert "data-tags='[\"Bad\"]'" in cal  # the Drink entry: habit tags only
    assert 'data-desc="1-2 doze"' in alice.get(f"/?month={YESTERDAY:%Y-%m}").text
    habits = alice.get("/habits").text
    assert "data-tags='[\"Bad\", \"Fine\"]'" in habits  # the habit matches any level's tags
    assert "#Fine" in habits
