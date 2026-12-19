"""One-off: merge several single-level habits into one multi-level habit.

    python -m scripts.merge_habits --merge "Alko=1,2,3,4" --merge "Coffie=10,11" \\
        --merge "Sex=5,12" --delete 9            # dry run: report, then roll back
    python -m scripts.merge_habits ... --apply   # really do it

Habit ids are listed from the lowest level to the highest. For each group:
  * each source habit's single level moves to the kept habit: alias = source name,
    description = source description, glow kept;
  * tags common to all sources stay on the habit, the rest go to the source's level;
  * entries move over and keep their level; when two land on the same day, the best one
    stays (done > missed > planned, then the higher level) and the others are deleted;
  * the kept habit is the one already named like the target, else the first id (renamed).
--delete removes habits that have no entries.

The database is DATABASE_URL from the environment, else from .env. It is never printed.
Everything runs in one transaction: any failed check aborts with nothing changed.
"""
import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

ROOT = Path(__file__).resolve().parent.parent
STATUS_RANK = {"done": 3, "missed": 2, "planned": 1}


class MergeError(Exception):
    pass


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        env = ROOT / ".env"
        for line in env.read_text().splitlines() if env.exists() else []:
            if line.startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip().strip("\"'")
    if not url:
        raise MergeError("DATABASE_URL is not set (environment or .env)")
    sys.path.insert(0, str(ROOT))
    from app.config import normalize_database_url

    return normalize_database_url(url)


def parse_group(spec: str) -> tuple[str, list[int]]:
    name, _, ids = spec.partition("=")
    if not name.strip() or not ids:
        raise MergeError(f"bad --merge {spec!r}: expected NAME=id,id,...")
    id_list = [int(i) for i in ids.split(",") if i.strip()]
    if len(id_list) < 2 or len(set(id_list)) != len(id_list):
        raise MergeError(f"bad --merge {spec!r}: need 2+ distinct habit ids")
    return name.strip(), id_list


def _ids(ids) -> str:
    return ",".join(str(int(i)) for i in ids)  # ints only: safe to inline


def _rows(conn: Connection, sql: str, **params):
    return conn.execute(text(sql), params).mappings().all()


def _tags_of_habits(conn: Connection, ids) -> dict[int, dict[int, str]]:
    out: dict[int, dict[int, str]] = {i: {} for i in ids}
    for r in _rows(conn, f"SELECT ht.habit_id, t.id, t.name FROM habit_tags ht JOIN tags t ON t.id = ht.tag_id "
                         f"WHERE ht.habit_id IN ({_ids(ids)})"):
        out[r["habit_id"]][r["id"]] = r["name"]
    return out


def merge_group(conn: Connection, target: str, ids: list[int], report: list[str]) -> None:
    habits = {r["id"]: r for r in _rows(conn, f"SELECT * FROM habits WHERE id IN ({_ids(ids)})")}
    missing = set(ids) - habits.keys()
    if missing:
        raise MergeError(f"{target}: habits not found: {sorted(missing)}")
    users = {h["user_id"] for h in habits.values()}
    if len(users) != 1:
        raise MergeError(f"{target}: habits belong to different users")
    user_id = users.pop()
    pictos = {h["pictogram"] for h in habits.values()}

    levels: dict[int, int] = {}
    for r in _rows(conn, f"SELECT id, habit_id FROM habit_levels WHERE habit_id IN ({_ids(ids)})"):
        if r["habit_id"] in levels:
            raise MergeError(f"{target}: habit {r['habit_id']} has more than one level; merge expects one")
        levels[r["habit_id"]] = r["id"]
    if set(levels) != set(ids):
        raise MergeError(f"{target}: habits without a level: {sorted(set(ids) - set(levels))}")

    keeper = next((i for i in ids if habits[i]["name"].casefold() == target.casefold()), ids[0])
    clash = _rows(conn, f"SELECT id, name FROM habits WHERE user_id = :u AND lower(name) = lower(:n) "
                        f"AND id NOT IN ({_ids(ids)})", u=user_id, n=target)
    if clash:
        raise MergeError(f"{target}: another habit already has this name (id {clash[0]['id']})")

    # Same-day clashes: keep the best entry per date.
    entries = _rows(conn, f"SELECT id, habit_id, date, status FROM entries WHERE habit_id IN ({_ids(ids)}) "
                          f"ORDER BY date, id")
    by_date: dict = {}
    for e in entries:
        by_date.setdefault(str(e["date"]), []).append(e)
    removed = []
    for day, items in by_date.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda e: (STATUS_RANK.get(e["status"], 0), ids.index(e["habit_id"])), reverse=True)
        keep, drop = items[0], items[1:]
        for e in drop:
            removed.append(e)
            report.append(f"  clash {day}: keep {habits[keep['habit_id']]['name']} ({keep['status']}), "
                          f"remove {habits[e['habit_id']]['name']} ({e['status']}) entry #{e['id']}")
    if removed:
        conn.execute(text(f"DELETE FROM entries WHERE id IN ({_ids(e['id'] for e in removed)})"))

    # Tags: common ones stay on the habit, the rest move to each source's level.
    tags = _tags_of_habits(conn, ids)
    common = set.intersection(*(set(t) for t in tags.values()))
    conn.execute(text("DELETE FROM habit_tags WHERE habit_id = :k"), {"k": keeper})
    for tag_id in sorted(common):
        conn.execute(text("INSERT INTO habit_tags (habit_id, tag_id) VALUES (:k, :t)"), {"k": keeper, "t": tag_id})

    # Levels: move each source's single level to the keeper, in the given order.
    for pos, hid in enumerate(ids):
        src = habits[hid]
        lvl = levels[hid]
        conn.execute(
            text("UPDATE habit_levels SET habit_id = :k, position = :p, alias = :a, description = :d WHERE id = :l"),
            {"k": keeper, "p": pos, "a": src["name"][:100], "d": (src["description"] or "").strip() or None, "l": lvl},
        )
        conn.execute(text("DELETE FROM level_tags WHERE level_id = :l"), {"l": lvl})
        for tag_id in sorted(set(tags[hid]) - common):
            conn.execute(text("INSERT INTO level_tags (level_id, tag_id) VALUES (:l, :t)"), {"l": lvl, "t": tag_id})

    conn.execute(text(f"UPDATE entries SET habit_id = :k WHERE habit_id IN ({_ids(ids)})"), {"k": keeper})
    conn.execute(text("UPDATE habits SET name = :n, description = '', archived = :f WHERE id = :k"),
                 {"n": target, "f": False, "k": keeper})
    others = [i for i in ids if i != keeper]
    conn.execute(text(f"DELETE FROM habit_tags WHERE habit_id IN ({_ids(others)})"))
    conn.execute(text(f"DELETE FROM habits WHERE id IN ({_ids(others)})"))

    report.append(f"{target}: keeps habit #{keeper} (was {habits[keeper]['name']!r}); "
                  f"merged {[habits[i]['name'] for i in others]}; moved {len(entries) - len(removed)} entries, "
                  f"removed {len(removed)} clashing"
                  + ("" if len(pictos) == 1 else f"; WARNING pictograms differ, keeping {habits[keeper]['pictogram']}"))
    report.append(f"  habit tags: {sorted(tags[ids[0]][t] for t in common) if common else []}")


def delete_habits(conn: Connection, ids: list[int], report: list[str]) -> None:
    if not ids:
        return
    found = {r["id"]: r["name"] for r in _rows(conn, f"SELECT id, name FROM habits WHERE id IN ({_ids(ids)})")}
    if set(ids) - found.keys():
        raise MergeError(f"--delete: habits not found: {sorted(set(ids) - found.keys())}")
    used = _rows(conn, f"SELECT habit_id, count(*) AS n FROM entries WHERE habit_id IN ({_ids(ids)}) GROUP BY habit_id")
    if used:
        raise MergeError(f"--delete: habits still have entries: {[(r['habit_id'], r['n']) for r in used]}")
    conn.execute(text(f"DELETE FROM level_tags WHERE level_id IN (SELECT id FROM habit_levels WHERE habit_id IN ({_ids(ids)}))"))
    conn.execute(text(f"DELETE FROM habit_levels WHERE habit_id IN ({_ids(ids)})"))
    conn.execute(text(f"DELETE FROM habit_tags WHERE habit_id IN ({_ids(ids)})"))
    conn.execute(text(f"DELETE FROM habits WHERE id IN ({_ids(ids)})"))
    report.append(f"deleted habits: {[found[i] for i in ids]}")


def summary(conn: Connection, habit_ids: list[int]) -> list[str]:
    lines = []
    for h in _rows(conn, f"SELECT id, name FROM habits WHERE id IN ({_ids(habit_ids)}) ORDER BY id"):
        tags = sorted(_tags_of_habits(conn, [h["id"]])[h["id"]].values())
        lines.append(f"  #{h['id']} {h['name']}  habit tags {tags}")
        for lv in _rows(conn, "SELECT l.id, l.position, l.alias, l.glow_color, l.description, "
                              "(SELECT count(*) FROM entries e WHERE e.level_id = l.id) AS n "
                              "FROM habit_levels l WHERE l.habit_id = :h ORDER BY l.position", h=h["id"]):
            ltags = sorted(r["name"] for r in _rows(conn, "SELECT t.name FROM level_tags lt JOIN tags t ON t.id = lt.tag_id "
                                                         "WHERE lt.level_id = :l", l=lv["id"]))
            lines.append(f"     L{lv['position'] + 1} {lv['alias']!s:24} glow {lv['glow_color'] or '-':8} "
                         f"tags {ltags!s:16} entries {lv['n']:3}  {lv['description'] or ''}")
    return lines


def check_invariants(conn: Connection) -> None:
    bad = conn.execute(text("SELECT count(*) FROM entries e JOIN habit_levels l ON l.id = e.level_id "
                            "WHERE l.habit_id <> e.habit_id")).scalar()
    if bad:
        raise MergeError(f"{bad} entries point at a level of another habit")
    empty = conn.execute(text("SELECT count(*) FROM habits h WHERE NOT EXISTS "
                              "(SELECT 1 FROM habit_levels l WHERE l.habit_id = h.id)")).scalar()
    if empty:
        raise MergeError(f"{empty} habits are left without levels")


def drop_unused_tags(conn: Connection, user_ids, report: list[str]) -> None:
    unused = _rows(conn, f"SELECT id, name FROM tags WHERE user_id IN ({_ids(user_ids)}) "
                         "AND id NOT IN (SELECT tag_id FROM habit_tags) AND id NOT IN (SELECT tag_id FROM level_tags)")
    if unused:
        conn.execute(text(f"DELETE FROM tags WHERE id IN ({_ids(r['id'] for r in unused)})"))
        report.append(f"dropped unused tags: {[r['name'] for r in unused]}")


def run(conn: Connection, groups: list[tuple[str, list[int]]], delete: list[int]) -> list[str]:
    """Do the whole merge on an open transaction; returns the report. Raises MergeError on a failed check."""
    all_ids = [i for _, ids in groups for i in ids] + delete
    if len(set(all_ids)) != len(all_ids):
        raise MergeError("a habit id appears in more than one group / --delete")
    users = {r["user_id"] for r in _rows(conn, f"SELECT user_id FROM habits WHERE id IN ({_ids(all_ids)})")} if all_ids else set()
    before = conn.execute(text("SELECT count(*) FROM entries")).scalar()
    report = [f"entries before: {before}", "BEFORE:"] + summary(conn, all_ids)
    for target, ids in groups:
        merge_group(conn, target, ids, report)
    delete_habits(conn, delete, report)
    drop_unused_tags(conn, users or {0}, report)
    check_invariants(conn)
    after = conn.execute(text("SELECT count(*) FROM entries")).scalar()
    report.append(f"entries after: {after}")
    kept = [r["id"] for r in _rows(conn, f"SELECT id FROM habits WHERE id IN ({_ids(all_ids)})")] if all_ids else []
    report += ["AFTER:"] + summary(conn, kept)
    return report


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--merge", action="append", default=[], metavar="NAME=ID,ID,...")
    p.add_argument("--delete", action="append", type=int, default=[], metavar="ID")
    p.add_argument("--apply", action="store_true", help="commit (default: dry run, rolled back)")
    args = p.parse_args(argv)
    try:
        groups = [parse_group(g) for g in args.merge]
        engine = create_engine(database_url())
        with engine.connect() as conn:
            trans = conn.begin()
            try:
                report = run(conn, groups, args.delete)
            except Exception:
                trans.rollback()
                raise
            print("\n".join(report))
            if args.apply:
                trans.commit()
                print("APPLIED: committed.")
            else:
                trans.rollback()
                print("DRY RUN: rolled back, nothing changed. Add --apply to commit.")
    except MergeError as e:
        print(f"ABORTED, nothing changed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
