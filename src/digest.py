"""Each person's morning list: pick, format, send, mark sent, export CSV."""

import csv
import html
import json
import os
import time
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from src import store, telegram
from src.config import ROOT
from src.models import Profile
from src.rules import graduate_fit, is_software_role, is_teaching_role, title_level

EXPORTS = ROOT / "private" / "exports"
FIRST_LIST_MAX = 10
FIT_ORDER = {"strong": 0, "good": 1, "weak": 2}
FIT_LABEL = {"strong": "🟢 Strong fit", "good": "🟡 Good fit", "weak": "⚪ Weak fit (filling a slot)"}
ATS_DOMAINS = {"greenhouse": ("greenhouse.io",), "lever": ("lever.co",), "ashby": ("ashbyhq.com",),
               "smartrecruiters": ("smartrecruiters.com",), "workday": ("myworkdayjobs.com",),
               "workable": ("workable.com",), "himalayas": ("himalayas.app",), "amazon": ("amazon.jobs",),
               "oracle": ("oraclecloud.com",), "eightfold": ("eightfold.ai", "careers.microsoft.com"),
               "rippling": ("rippling.com",), "weworkremotely": ("weworkremotely.com",),
               "ycombinator": ("ycombinator.com",), "jibe": (), "remoteok": ("remoteok.com",),
               "remotive": ("remotive.com",), "workingnomads": ("workingnomads.com",),
               "jobspresso": ("jobspresso.co",), "hasjob": ("hasjob.co",),
               "hackernews": ("news.ycombinator.com",), "jooble": ("jooble.org",),
               "careerjet": ("jobviewtrack.com", "careerjet.co.in"), "atlassian": ("icims.com", "atlassian.com"),
               "ripplehire": ("ripplehire.com",), "phenom": (), "avature": ("avature.net",), "talentbrew": (),
               "icims": ("icims.com",), "socgen": ("societegenerale.com",), "jobicy": ("jobicy.com",),
               "adzuna": ("adzuna.in",), "linkedin": ("linkedin.com",), "hirist": ("hirist.tech",),
               "iimjobs": ("iimjobs.com",), "instahyre": ("instahyre.com",), "unstop": ("unstop.com",),
               "foundit": ("foundit.in",), "shine": ("shine.com",), "timesjobs": ("timesjobs.com",),
               "ambitionbox": ("ambitionbox.com",), "wellfound": ("wellfound.com",),
               "internshala": ("internshala.com",), "themuse": ("themuse.com",), "cutshort": ("cutshort.io",),
               "google": ("google.com",), "apple": ("jobs.apple.com",), "ibm": ("ibm.com",),
               "goldman": ("higher.gs.com",), "sapsf": (), "makemytrip": ("careers.makemytrip.com",),
               "sitemap": (), "freshersworld": ("freshersworld.com",)}
ATS_JOB_PAGE = {
    "greenhouse": "https://job-boards.greenhouse.io/{board}/jobs/{id}",
    "lever": "https://jobs.lever.co/{board}/{id}",
    "ashby": "https://jobs.ashbyhq.com/{board}/{id}",
    "smartrecruiters": "https://jobs.smartrecruiters.com/{board}/{id}",
    "workday": "{board}/details/{id}",             # board is the career site URL
    "workable": "https://apply.workable.com/{board}/j/{id}",
    "himalayas": "{id}",                           # the ID is the job's Himalayas URL
    "amazon": "https://www.amazon.jobs/en/jobs/{id}",
    "oracle": "{site}/job/{id}",                   # site is the board URL without query or trailing slash
    "eightfold": "{site}/job/{id}",                # e.g. https://qualcomm.eightfold.ai/careers/job/<id>
    "rippling": "https://ats.rippling.com/{board}/jobs/{id}",
    "weworkremotely": "{id}",                      # the ID is the job's We Work Remotely URL
    "ycombinator": "https://www.ycombinator.com/jobs",   # YC job pages need the company slug too
    "jibe": "{site}/careers-home/jobs/{id}",       # board is the career site's base URL
    "remoteok": "{id}",                            # the job boards below use the job's board URL as its ID
    "remotive": "{id}",
    "workingnomads": "{id}",
    "jobspresso": "{id}",
    "hasjob": "{id}",
    "hackernews": "https://news.ycombinator.com/item?id={id}",
    "jooble": "https://jooble.org/jdp/{id}",
    "careerjet": "https://www.careerjet.co.in",   # its job links change on every call; no stable page
    "atlassian": "https://www.atlassian.com/company/careers/all-jobs",
    "ripplehire": "{board}",                       # job pages need the site token, which the board holds
    "phenom": "{site}/job/{id}",                   # board is the career site URL with its locale path
    "avature": "{site}/JobDetail/{id}",            # site is the portal URL without the search words
    "talentbrew": "{site}",                        # job pages need the title and city too
    "icims": "{site}/jobs/{id}/job",
    "socgen": "{site}/en/jobs",                    # job pages need the title too
    "jobicy": "{id}",                              # the ID is the job's Jobicy URL
    "adzuna": "https://www.adzuna.in/details/{id}",
    "linkedin": "https://www.linkedin.com/jobs/view/{id}",
    "hirist": "https://www.hirist.tech/j/job-{id}",
    "iimjobs": "https://www.iimjobs.com/j/job-{id}",
    "instahyre": "https://www.instahyre.com/search-jobs/",   # job pages need the title too
    "unstop": "https://unstop.com/jobs",            # job pages need the title too
    "foundit": "https://www.foundit.in/",
    "shine": "https://www.shine.com/",
    "timesjobs": "https://www.timesjobs.com/jobs",   # job pages need an encoded key, not the ID
    "ambitionbox": "https://www.ambitionbox.com/jobs",
    "wellfound": "https://wellfound.com/jobs",
    "internshala": "https://internshala.com/internships",
    "themuse": "https://www.themuse.com/jobs",
    "cutshort": "https://cutshort.io/jobs",
    "google": "https://www.google.com/about/careers/applications/jobs/results/{id}",
    "apple": "https://jobs.apple.com/en-in/search",
    "ibm": "https://careers.ibm.com/careers/JobDetail?jobId={id}",
    "goldman": "https://higher.gs.com/results",
    "sapsf": "{site}/search/",                     # site is the career site without its filter
    "makemytrip": "https://careers.makemytrip.com/",
    "sitemap": "{site}",                           # the sitemap itself; job links are on the company's host
    "freshersworld": "https://www.freshersworld.com/jobs",
}


def tz() -> ZoneInfo:
    try:
        return ZoneInfo(os.environ.get("TZ") or "Asia/Kolkata")
    except (ValueError, KeyError):  # e.g. ":UTC", which some hosts set and ZoneInfo can't read
        return ZoneInfo("Asia/Kolkata")


# ---------------------------------------------------------------- picking

def pending(conn, profile_id: str) -> list:
    """Scored matches not yet delivered (or whose sending failed), for jobs that are still open.
    Jobs the AI rated "no" (a different kind of work) are never sent, not even to fill the list; they stay in the CSV."""
    return conn.execute(
        """SELECT m.*, j.title, j.company, j.location_raw, j.cities, j.work_mode, j.apply_url, j.ats_id,
                  j.posted_at, j.first_seen, j.source, s.type AS source_type, s.board
           FROM matches m JOIN jobs j ON j.job_key = m.job_key JOIN sources s ON s.name = j.source
           WHERE m.profile_id = ? AND m.fit != 'no' AND m.delivery IN ('pending', 'failed') AND m.decision = 'none'
             AND j.lifecycle = 'open'""",
        (profile_id,),
    ).fetchall()


def pick(rows: list, size: int) -> tuple[list, list]:
    """Best first: strong, then good, weak only to fill. Newest first within a level. Returns (today, overflow)."""
    ordered = sorted(rows, key=lambda r: (FIT_ORDER[r["fit"]], -_ts(r["posted_at"] or r["first_seen"])))
    return ordered[:size], ordered[size:]


def _ts(value: str | None) -> float:
    try:
        return datetime.fromisoformat(value).timestamp() if value else 0
    except ValueError:
        return 0


def list_size(conn, profile: Profile) -> int:
    ever_sent = conn.execute("SELECT 1 FROM matches WHERE profile_id = ? AND delivery = 'sent' LIMIT 1",
                             (profile.id,)).fetchone()
    return profile.size if ever_sent else min(profile.size, FIRST_LIST_MAX)


# ---------------------------------------------------------------- links

def usual_hosts(conn) -> dict[str, set[str]]:
    """Per source, the apply-link hosts used by at least 20% of its jobs (e.g. stripe.com for Stripe)."""
    rows = conn.execute("SELECT source, apply_url FROM jobs").fetchall()
    counts: dict[str, dict[str, int]] = {}
    for r in rows:
        host = urlsplit(r["apply_url"]).hostname or ""
        counts.setdefault(r["source"], {}).setdefault(host, 0)
        counts[r["source"]][host] += 1
    out = {}
    for source, hosts in counts.items():
        total = sum(hosts.values())
        out[source] = {h for h, n in hosts.items() if n >= 0.2 * total}
    return out


def safe_apply_url(url: str, source_type: str, board: str, ats_id: str, allowed_hosts: set[str]) -> str:
    """The job's own link if it is https on the ATS or the company's usual host; else the plain ATS job page."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    on_ats = any(host == d or host.endswith("." + d) for d in ATS_DOMAINS.get(source_type, ()))
    if parts.scheme == "https" and (on_ats or host in allowed_hosts):
        return url
    site = board.split("?")[0].rstrip("/")
    return ATS_JOB_PAGE[source_type].format(board=board, site=site, id=ats_id)


# ---------------------------------------------------------------- formatting

def e(text) -> str:
    return html.escape(str(text), quote=False)


def _list(raw: str | None, limit: int = 6) -> str:
    items = json.loads(raw or "[]")[:limit]
    return ", ".join(e(i) for i in items)


def place(row) -> str:
    cities = json.loads(row["cities"] or "[]")
    where = ", ".join(cities) if cities else (row["location_raw"] or "")
    if len(where) > 80:
        where = where[:77] + "…"
    mode = row["work_mode"] if row["work_mode"] != "unknown" else ""
    return " · ".join(x for x in (where, mode) if x)


def job_message(row, url: str) -> str:
    lines = [f"<b>{e(row['title'])}</b>", f"{e(row['company'])} · {e(place(row))}", FIT_LABEL[row["fit"]]]
    if matched := _list(row["matched_skills"]):
        lines.append(f"✓ {matched}")
    if missing := _list(row["missing_skills"]):
        lines.append(f"✗ Missing: {missing}")
    if flags := _list(row["red_flags"], 3):
        lines.append(f"⚠ {flags}")
    if row["reason"]:
        lines.append(f"<i>{e(row['reason'])}</i>")
    lines.append(f'<a href="{html.escape(url, quote=True)}">Apply</a>')
    return "\n".join(lines)


def scan_footer(conn, run_id: str | None) -> str:
    if not run_id:
        return "No collection run yet"
    ok, total = conn.execute(
        "SELECT COALESCE(SUM(result = 'ok'), 0), COUNT(*) FROM source_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    started = conn.execute("SELECT started FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    at = datetime.fromisoformat(started[0]).astimezone(tz()).strftime("%H:%M") if started else "?"
    return f"Scanned {ok} of {total} sources · run at {at}"


def header(count: int, today: list) -> str:
    date = datetime.now(tz()).strftime("%a %d %b")
    if not count:
        return f"<b>{date}</b>\nNo new matches today."
    by_fit = {f: sum(r["fit"] == f for r in today) for f in FIT_ORDER}
    parts = [f"{n} {f}" for f, n in by_fit.items() if n]
    return f"<b>{date}</b> · {count} new match{'es' if count > 1 else ''} ({', '.join(parts)})"


# ---------------------------------------------------------------- export

def export_csv(conn, profile: Profile) -> None:
    """Rewrite private/exports/<person>.csv with every match: sent, overflow and not yet sent."""
    EXPORTS.mkdir(parents=True, exist_ok=True)
    rows = conn.execute(
        """SELECT m.scored_at, m.fit, j.title, j.company, j.location_raw, j.work_mode, m.delivery, m.decision,
                  j.apply_url, m.reason, m.matched_skills, m.missing_skills, j.lifecycle
           FROM matches m JOIN jobs j ON j.job_key = m.job_key
           WHERE m.profile_id = ? ORDER BY m.scored_at DESC""",
        (profile.id,),
    ).fetchall()
    with open(EXPORTS / f"{profile.id}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scored_at", "fit", "title", "company", "location", "work_mode", "delivery", "decision",
                    "apply_url", "reason", "matched_skills", "missing_skills", "job_status"])
        for r in rows:
            r = dict(r)
            r["matched_skills"] = "; ".join(json.loads(r["matched_skills"] or "[]"))
            r["missing_skills"] = "; ".join(json.loads(r["missing_skills"] or "[]"))
            w.writerow(r.values())


# File names inside EXPORTS, joined at call time so tests that point EXPORTS elsewhere never touch the real files.
ALL_JOBS_CSV = "all_jobs.csv"
INDIA_INTERNSHIPS_CSV = "india_internships.csv"
GRAD_YEAR = 2027
GRADUATES_CSV = f"graduates_{GRAD_YEAR}.csv"
GRAD_REASON_ORDER = [f"{GRAD_YEAR} batch", "campus / graduate / fresher role", "internship", "fresher role (0 years)"]


def _date(value: str | None) -> str:
    """ISO timestamp -> local YYYY-MM-DD, so the column sorts and filters well in a spreadsheet."""
    if not value:
        return ""
    try:
        d = datetime.fromisoformat(value)
    except ValueError:
        return value
    return (d.astimezone(tz()) if d.tzinfo else d).strftime("%Y-%m-%d")


def export_all_jobs(conn, path=None) -> int:
    """Write every collected job, newest first, to one CSV for filtering by hand. No AI involved.

    Returns the number of jobs written.
    """
    return _export_jobs(conn, path or EXPORTS / ALL_JOBS_CSV, lambda r: True)


def is_india_internship(r) -> bool:
    """An open software internship (intern/trainee/apprentice title) that someone in India can take."""
    return (r["india_eligible"] == "yes" and r["lifecycle"] != "closed" and title_level(r["title"]) == "intern"
            and is_software_role(r["title"], r["description"] or ""))


def graduate_reason(r, year: int = GRAD_YEAR) -> str | None:
    """Why an open software job in India suits a student graduating in `year`, or None."""
    if (r["india_eligible"] != "yes" or r["lifecycle"] == "closed"
            or not is_software_role(r["title"], r["description"] or "")):
        return None
    return graduate_fit(r["title"], r["description"] or "", r["experience_min"], r["experience_max"], year)


def bot_list(r) -> tuple[str, str | None]:
    """Which subscriber list a job belongs on, from its text: ("teaching", None), ("internship", None),
    ("graduate", reason) or ("", None). Being open and India-eligible is assumed here; pick_lists checks those
    itself. Teaching comes first: an "Online Coding Faculty" job is teaching, not a software job."""
    row = {**dict(r), "lifecycle": "open", "india_eligible": "yes"}
    if is_teaching_role(row["title"]):
        return "teaching", None
    if is_india_internship(row):
        return "internship", None
    if reason := graduate_reason(row):
        return "graduate", reason
    return "", None


def _list_rules_version() -> str:
    """Changes whenever the code that decides a job's list changes, so every job is worked out again."""
    import hashlib
    import inspect

    from src import rules
    code = "".join(inspect.getsource(x) for x in (rules, is_india_internship, graduate_reason, bot_list))
    return hashlib.sha256(f"{code}{GRAD_YEAR}".encode()).hexdigest()[:16]


def label_jobs(conn) -> int:
    """Store each job's list (bot_list) so the bot can pick jobs without reading descriptions, which is
    slow over the network. New and changed jobs have no label yet. Returns the number labelled."""
    version = _list_rules_version()
    sql = "SELECT job_key, title, description, experience_min, experience_max, list_kind, grad_reason FROM jobs"
    if store.get_state(conn, "list_rules_version") == version:
        sql += " WHERE list_kind IS NULL"
    # When the rules changed every job is worked out again, but only the ones whose list changed are written:
    # each rewritten row costs Turso sync quota (the replica downloads it again).
    changed = []
    for r in conn.execute(sql).fetchall():
        kind, reason = bot_list(r)
        if (r["list_kind"], r["grad_reason"]) != (kind, reason):
            changed.append([r["job_key"], kind, reason])
    store.set_list_labels(conn, changed)
    store.set_state(conn, "list_rules_version", version)
    return len(changed)


def grad_reason_order(year: int = GRAD_YEAR) -> list[str]:
    return [f"{year} batch"] + GRAD_REASON_ORDER[1:]


def export_india_internships(conn, path=None) -> int:
    """Write open software internships (intern/trainee/apprentice titles) that someone in India can take.

    Returns the number of jobs written.
    """
    return _export_jobs(conn, path or EXPORTS / INDIA_INTERNSHIPS_CSV, is_india_internship)


def export_graduates(conn, path=None, year=GRAD_YEAR) -> int:
    """Write open software jobs in India that a student graduating in `year` can apply to, with a `why` column.

    Jobs that name the year come first, then campus/graduate roles, internships and 0-year roles.
    Returns the number of jobs written.
    """
    order = grad_reason_order(year)
    return _export_jobs(conn, path or EXPORTS / f"graduates_{year}.csv", lambda r: graduate_reason(r, year),
                        extra="why", sort=lambda reason: order.index(reason))


def _export_jobs(conn, path, keep, extra=None, sort=None) -> int:
    """keep(row) -> falsy to leave a job out. With `extra`, its value goes in a last column of that name,
    and `sort(value)` (if given) groups rows by it, newest first within a group."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in conn.execute(
        """SELECT j.*, s.type AS source_type, s.board
           FROM jobs j JOIN sources s ON s.name = j.source
           ORDER BY COALESCE(j.posted_at, j.first_seen) DESC"""
    ):
        value = keep(r)
        if value:
            rows.append((r, value))
    if sort:
        rows.sort(key=lambda rv: sort(rv[1]))  # stable: keeps newest first inside each group
    hosts = usual_hosts(conn)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # -sig: Excel then reads ₹, é, etc. correctly
        w = csv.writer(f)
        w.writerow(["posted", "first_seen", "company", "title", "department", "location", "cities", "work_mode",
                    "india_eligible", "experience_min", "experience_max", "salary", "status", "apply_url"]
                   + ([extra] if extra else []))
        for r, value in rows:
            url = safe_apply_url(r["apply_url"], r["source_type"], r["board"], r["ats_id"] or "",
                                 hosts.get(r["source"], set()))
            w.writerow([_date(r["posted_at"]), _date(r["first_seen"]), r["company"], r["title"],
                        r["department"] or "", r["location_raw"] or "", "; ".join(json.loads(r["cities"] or "[]")),
                        r["work_mode"] or "", r["india_eligible"] or "",
                        "" if r["experience_min"] is None else r["experience_min"],
                        "" if r["experience_max"] is None else r["experience_max"],
                        r["salary"] or "", r["lifecycle"], url]
                       + ([value] if extra else []))
    return len(rows)


# ---------------------------------------------------------------- send

def send_digest(conn, profile: Profile, run_id: str | None, dry_run: bool = False, once_a_day: bool = False) -> dict:
    """Send today's list. A match is marked `sent` only after Telegram accepts its message.

    once_a_day (the daily run): skip if this person's list already went out today, so a run that is
    restarted after a crash doesn't send a second list. Whatever it didn't finish goes out tomorrow.
    """
    day_key, today_local = f"digest_day:{profile.id}", datetime.now(tz()).date().isoformat()
    if once_a_day and not dry_run and store.get_state(conn, day_key) == today_local:
        return {"sent": 0, "failed": 0, "overflow": 0, "dry_run": False, "skipped": "already sent today"}
    today, overflow = pick(pending(conn, profile.id), list_size(conn, profile))
    hosts = usual_hosts(conn)
    messages = [(r, job_message(r, safe_apply_url(r["apply_url"], r["source_type"], r["board"], r["ats_id"],
                                                  hosts.get(r["source"], set()))))
                for r in today]
    head, foot = header(len(today), today), scan_footer(conn, run_id)

    if dry_run or not profile.telegram_chat_id:
        print(f"--- {profile.name} ({'dry run' if dry_run else 'no telegram_chat_id; not sent'})")
        print(head)
        for _, text in messages:
            print("\n" + text)
        print("\n" + foot)
        export_csv(conn, profile)
        return {"sent": 0, "failed": 0, "overflow": len(overflow), "dry_run": True}

    chat = profile.telegram_chat_id
    telegram.send_message(chat, head)  # if this fails, nothing is marked and everything stays pending
    store.set_state(conn, day_key, today_local)
    sent = failed = 0
    for row, text in messages:
        try:
            msg_id = telegram.send_message(chat, text, telegram.decision_buttons(row["id"]), quiet=True)
        except telegram.TelegramError:
            failed += 1
            with conn:
                conn.execute("UPDATE matches SET delivery = 'failed' WHERE id = ?", (row["id"],))
            continue
        sent += 1
        with conn:
            conn.execute("UPDATE matches SET delivery = 'sent', sent_at = ?, telegram_message_id = ? WHERE id = ?",
                         (store.now(), msg_id, row["id"]))
        time.sleep(0.5)  # stay well under Telegram's per-chat rate limit
    with conn:  # no carry-over: what didn't fit today is only in the CSV
        conn.executemany("UPDATE matches SET delivery = 'overflow' WHERE id = ?", [(r["id"],) for r in overflow])
    try:
        telegram.send_message(chat, foot + (f"\n⚠ {failed} job(s) failed to send; will retry next run" if failed else ""),
                              quiet=True)
    except telegram.TelegramError:
        pass  # the jobs themselves were delivered
    export_csv(conn, profile)
    return {"sent": sent, "failed": failed, "overflow": len(overflow), "dry_run": False}
