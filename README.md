# AI Job Finder

Collects tech jobs every 3 days from company job boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workday,
Workable, Oracle Cloud HCM, Eightfold, Rippling, Jibe, SuccessFactors and more), big employers' own career sites
(Amazon, Google, Apple, IBM, Goldman Sachs, Wipro, HCLTech, Uber, ...), Indian job portals (LinkedIn, Naukri via
AmbitionBox, Foundit, Hirist, Instahyre, TimesJobs, Shine, Cutshort, Wellfound, Internshala, Freshersworld,
Unstop) and remote job boards, keeps the ones open to people in India, and sends each person a short ranked list
on Telegram by 7:00 AM IST.

**Try the bot:** [@Bot_Jobfinder_bot](https://t.me/Bot_Jobfinder_bot). Send `/start` to subscribe.

Design: `AI_Job_Finder_Project_Report.md`. Build plan and status: `PLAN.md`.

## Architecture

The tool runs on three free services, so this Mac can stay off: **GitHub Actions** collects jobs every 3 days,
**Turso** (a hosted SQLite database) stores everything, and **Vercel** runs the Telegram bot.

```mermaid
flowchart LR
    subgraph web["Job sources on the internet"]
        ats["Company job boards<br/>Greenhouse, Lever, Ashby,<br/>Workday, Oracle, ..."]
        sites["Career sites<br/>Amazon, Google, Wipro, ..."]
        portals["India portals<br/>LinkedIn, Naukri, Foundit, ..."]
        remote["Remote boards and APIs<br/>Remote OK, Jooble, YC, ..."]
    end

    subgraph gha["GitHub Actions (daily.yml, 6:45 AM IST every 3rd day)"]
        daily["src.main daily"]
        collect["1. Collect<br/>src/collect/* + normalize.py<br/>one adapter per source type"]
        replica[("local copy<br/>private/replica/jobs.db")]
        bcast["2. Share<br/>broadcast.py: internships +<br/>2027-grad jobs per subscriber"]
        healthd["3. Check<br/>health.py: alerts,<br/>weekly summary"]
    end

    turso[("Turso (US East)<br/>jobs, subscribers, filters,<br/>watches, applications, runs")]

    subgraph vercel["Vercel (US East, iad1)"]
        bot["api/telegram.py<br/>bot webhook<br/>→ commands.py"]
        cron["api/health.py<br/>cron, 12:00 IST"]
    end

    tgapi(["Telegram servers"])
    users(["Subscribers<br/>and the owner"])

    daily --> collect -->|"fetch pages / APIs"| web
    collect -->|"new and changed jobs"| replica
    replica <-->|"sync: reads local,<br/>writes go to Turso"| turso
    daily --> bcast
    replica --> bcast
    bcast -->|"send lists"| tgapi
    daily --> healthd -->|"alerts to owner"| tgapi

    users <-->|"/start, /search, taps"| tgapi
    tgapi -->|"POST each message<br/>(secret header)"| bot
    bot <-->|"queries over the network"| turso
    bot -->|"replies, CSV files"| tgapi
    cron -->|"did today's run finish?"| turso
    cron -->|"alert if missing"| tgapi
    tgapi --> users
```

**How the jobs get collected and stored.** At 6:45 AM IST on every 3rd day of the month (1st, 4th, 7th, ...) GitHub starts the `daily` workflow on one of its
servers. It installs the project, opens Turso with `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` (repo secrets) and
pulls a local copy of the database (`TURSO_REPLICA`). Each source in `config/sources.yaml` is fetched by its
adapter, cleaned up by `normalize.py` (city, work mode, India eligibility, experience), and new or changed jobs are
written. Reads come from the local copy, so they are fast; every write goes straight to Turso. When the run ends
the GitHub server is thrown away, and Turso holds the only copy.

**How the jobs reach people.** The same run builds each subscriber's two lists (new software internships and new
jobs for 2027 graduates), applies their `/filters`, `/watch` and `/pause` settings stored in Turso, and sends them
through Telegram's API with `TELEGRAM_BOT_TOKEN`. It records which jobs were sent, so nobody gets one twice.

**How the bot connects.** The bot is not a program that keeps running. Telegram was told once (with the `webhook`
command) to send every message to `https://<app>.vercel.app/api/telegram`. Each time someone sends `/start`,
`/search react` or taps a button, Telegram makes a request to that address; Vercel starts `api/telegram.py`,
which checks the secret header (`TELEGRAM_WEBHOOK_SECRET`), opens Turso directly (no local copy, since a Vercel
function has no lasting disk), runs the command in `commands.py`, replies through Telegram, and stops. The
function runs in US East next to the database, so each query is quick.

**What if a run is missed.** A Vercel cron calls `api/health.py` once a day (12:00 IST). It reads the run history
in Turso and messages the owner on Telegram if the morning run has not finished. The workflow also re-enables its
own schedule after every run, because GitHub turns schedules off in repos with no activity for 60 days.

The AI-ranked personal lists (`match` with `claude -p`, profiles and resumes) need files that stay on this Mac, so
they run only when `daily` is run here; on GitHub there are no profiles and that step does nothing.

## Setup (once)

```sh
uv sync                       # Python 3.12 and the dependencies
cp .env.example .env          # then fill in the Telegram bot token and your own chat ID
claude                        # log in to Claude Code once; matching runs `claude -p` on your plan
```

That is enough to run commands on this Mac. The scheduled run and the bot are hosted (next section), so nothing
has to be installed on the Mac for them. `launchd/README.md` describes the old Mac schedule, which should stay
off while hosting is used so the two don't both send the lists.

## Hosting (free, always on, Mac can be off)

| Part | Where | Set up in |
| --- | --- | --- |
| Database | [Turso](https://turso.tech) (hosted SQLite), US East | `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` |
| Daily run (6:45) | GitHub Actions | `.github/workflows/daily.yml`, repo secrets |
| Bot | Vercel function; Telegram sends each message to it | `api/telegram.py`, `vercel.json`, Vercel env vars |
| Stale-run alert | Vercel cron, once a day | `api/health.py` |

- With `TURSO_DATABASE_URL` set, every command uses Turso instead of `private/jobs.db`. `TURSO_REPLICA=<file>`
  keeps a local copy so reads are fast (the daily run uses this); without it each query goes over the network.
- Point Telegram at the hosted bot with `uv run python -m src.main webhook https://<app>.vercel.app/api/telegram`
  (needs `TELEGRAM_WEBHOOK_SECRET`, the same value as on Vercel). While the webhook is set, `bot` and `taps`
  on this Mac can't read messages; `webhook --off` switches back.
- Run the daily job by hand from the repo's Actions tab: **daily → Run workflow**.
- GitHub stops schedules in repos with no activity for 60 days; the workflow re-enables itself after each run,
  and the Vercel cron tells you on Telegram if a day's run is missing.

## Run

```sh
uv run python -m src.main daily              # everything: collect, match, send (what the 6:45 job runs)
uv run python -m src.main collect            # only fetch jobs (no AI); also refreshes all_jobs.csv
                                             # skips sources scanned in the last day: --days N to change, --all to scan every one
uv run python -m src.main export             # rewrite private/exports/all_jobs.csv from the stored jobs
uv run python -m src.main match              # only score new jobs for each person
uv run python -m src.main digest --dry-run   # print each person's list without sending it
uv run python -m src.main bot                # keep running and answer bot commands within a second (Ctrl+C stops it)
                                             # only after `webhook --off`; normally the Vercel bot answers
uv run python -m src.main health             # the weekly health summary (add --send to send it to you)
uv run pytest -q                             # offline tests
```

Logs from the scheduled run are in the repo's Actions tab (each **daily** run), and the bot's in the Vercel
project's logs. Runs on this Mac log to `private/logs/`.

## Browse every job yourself (no AI)

`collect` writes `private/exports/all_jobs.csv`: every job found so far, newest first, with company, title,
location, work mode, India eligibility, experience range, salary (when listed), status (open, possibly_closed,
closed) and apply link. Open it in Excel, Numbers or Google Sheets and filter it yourself.
No Claude login or Telegram setup is needed for this.

## Share the bot (no setup per person)

Anyone who opens the bot and taps **Start** is subscribed. Every 3 days the scheduled run sends all subscribers the
same two lists, with no profile and no AI: new **software internships** and new **jobs for 2027 graduates** open
to people in India (any city, or remote). They use the rules behind `india_internships.csv` and
`graduates_2027.csv`; an internship appears only in the first list. Each list shows up to 25 jobs a day
(postings older than 14 days are left out), and one posting in several cities is listed once.

Bot commands (`/help` lists them in the bot):

| Command | What it does |
|---|---|
| `/start`, `/stop` | subscribe (and get the last 2 weeks' jobs as a CSV), unsubscribe |
| `/latest` | the last 2 weeks' jobs as a CSV, narrowed by their filters |
| `/search react`, `/city pune` | open jobs (last 30 days) matching words, or in a city (`/city remote` too), as a CSV |
| `/filters` | their daily list and `/latest` only for some cities (or remote) and/or only internships or only jobs; `/filters type teaching` swaps the software lists for teaching, tutoring and education jobs |
| `/watch google`, `/unwatch` | new jobs at that company go at the top of their daily list |
| `/pause 7`, `/resume` | no daily list for N days (up to 60) |
| `/a_123`, `/u_123`, `/applied` | each job in the daily list ends with a tappable `/a_<number>` (also the CSV's `id` column) to mark it applied; `/applied` lists them |
| `/stats` | counts, top companies and cities; the owner also sees subscribers, filters, watches and applications |
| `/feedback text` | forwards the message to the owner (5 a day per person) |
| `/id`, `/help` | their chat ID; the command list |

The owner (`OPERATOR_TELEGRAM_CHAT_ID`) can also send `/active` to see who is subscribed; it appears only in
the owner's `/` menu. The daily run refreshes the menu; `uv run python -m src.main commands` does it now.
The bot runs on Vercel and answers at any time, even with this Mac off (see Hosting). People who block the bot are
unsubscribed automatically. Code: `src/commands.py` (commands) and `src/broadcast.py` (the lists).

```sh
uv run python -m src.main share                 # collect (skips sources scanned in the last day), then send
                                                # the new jobs to every subscriber; --days N or --all to change
uv run python -m src.main broadcast --dry-run   # print the next list and the subscriber count, send nothing
```

`share` can run any time, more than once a day: each job is sent only once, and nothing is sent when there is
nothing new. The scheduled daily run also sends the lists, at most once a day.

## Add a person with their own AI-ranked list (about 5 minutes)

1. Ask them to open the bot in Telegram and send `/id`. The bot replies with their chat ID right away
   right away (the hosted bot is always on).
2. Copy the template: `cp config/profiles/example.yaml config/profiles/<name>.yaml`. The file name is their ID.
3. Fill in `name`, `telegram_chat_id`, `target_roles`, `seniority`, `experience_years`, skills and `locations`.
   The comments in the template explain each field.
4. Optional: save their resume as plain text in `private/resumes/<name>.txt` and set `resume_file`.
5. Check it: `uv run python -m src.main match` then `uv run python -m src.main digest --dry-run`.

Their first list covers only jobs from the last 7 days and has at most 10 jobs.

## Add a company (about 2 minutes)

1. Find its job board. The board name is the last part of the URL:
   - Greenhouse: `boards.greenhouse.io/<board>` or `job-boards.greenhouse.io/<board>`
   - Lever: `jobs.lever.co/<board>`
   - Ashby: `jobs.ashbyhq.com/<board>`
   - SmartRecruiters: `jobs.smartrecruiters.com/<board>` (the board name is case-sensitive)
   - Workday: use the whole career site URL as the board, e.g.
     `board: "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"`
   - Workable: `apply.workable.com/<board>`
   - Rippling: `ats.rippling.com/<board>/jobs`
   - Oracle Cloud HCM: use the whole career site URL, e.g.
     `board: "https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001"`
   - Eightfold: the career site URL plus the company's domain, e.g.
     `board: "https://qualcomm.eightfold.ai/careers?domain=qualcomm.com"`
   - Jibe (iCIMS): the career site's base URL, e.g. `board: "https://careers.amd.com"`
   - Amazon: `type: amazon, board: IND` (a country code; only tech job categories are kept)
   - RippleHire: the career site link with its token, plus `#list/geo=India` where the site offers that filter, e.g.
     `board: "https://ltimindtree.ripplehire.com/candidate/?token=xviyQvbnyYZdGtozXoNm#list/geo=India"`
   - Phenom: the career site URL with its locale path, e.g. `board: "https://careers.nttdata.com/global/en"`
   - Avature: the portal URL plus the search words, e.g.
     `board: "https://jobs.siemens.com/en_US/externaljobs?search=India"`
   - TalentBrew (Radancy), iCIMS classic: the career site's base URL, e.g. `board: "https://careers.arm.com"`
     or `board: "https://ideasglobal-sas.icims.com"`. These are read through the site's sitemap and job pages.
   - SAP SuccessFactors: the career site URL plus its India filter, e.g. `type: sapsf,
     board: "https://careers.wipro.com?location=India"` (look at the site's search results to find the filter)
   - Any other site whose sitemap lists job pages with a number at the end of the URL: `type: sitemap` and the
     sitemap URL, e.g. `board: "https://jobs.uber.com/en/jobs/sitemap.xml"` (the pages need schema.org job data)
2. Add a line to `config/sources.yaml`: `- {name: Acme, type: lever, board: acme}`
3. Check it: `uv run python -m src.main collect` should show `ok  Acme  N jobs`.

On its first scan, jobs older than 7 days are stored as already seen, so nobody gets a flood of old jobs.
To pause a company, add `active: false` to its line.

SmartRecruiters, Workday, Oracle, Eightfold, Rippling, RippleHire, Phenom, Avature, TalentBrew, iCIMS,
SuccessFactors, LinkedIn and Instahyre sources open each new job's page once for its description, so a big
source's first scan takes a few minutes; later scans only open new jobs. They open at most 100-200 new jobs per
scan, newest first where the site allows; the rest follow on the next scans.

### Job portals and career sites read through their web pages (added 2026-10-25)

These need no key or login. Most of them refuse unknown programs but answer a normal browser, so these readers
send a browser User-Agent. LinkedIn Jobs, Foundit, Google Careers, Wipro and HCLTech use pages their robots.txt
asks crawlers to avoid; they are read on purpose, about one call a second (LinkedIn every 2 seconds, and it
stops opening job pages at the first "slow down" answer). Code: `src/collect/indiaportals.py` (portals),
`src/collect/careersites.py` (company sites) and `src/collect/jobpages.py` (sitemap and job-page readers).
- Short descriptions only: Hirist, iimjobs, Foundit, Naukri via AmbitionBox (skills list), TimesJobs, Shine and
  IBM (a snippet). The AI match has less to go on for these.
- AmbitionBox shows Naukri's jobs. Only the first page (20 newest) of each list is readable without a bot check,
  so its source lists 15 keyword pages.
- Instahyre's list has no dates or sort order, and many of its jobs are years old.
- Shine's API was slow and returned errors for a while on 2026-10-25; a failed scan just shows in the health summary.
- Wellfound, TimesJobs, The Muse and Uber also return jobs outside India; the rules drop those.

Still left out (details and reasons in `config/unsupported_sources.yaml`):
- Bot checks even for a browser User-Agent: Indeed, Glassdoor, Naukri's own search (reCAPTCHA), SimplyHired,
  ZipRecruiter, Monster, Startup Jobs, StepStone, Totaljobs, SEEK, JobStreet, Bayt, GulfTalent and others.
  These would need a real (headless) browser.
- Reachable but few India tech jobs: Apna, WorkIndia, Golang Cafe, remote boards such as JustRemote and Flexa,
  and US / UK / Europe portals.
- Company sites whose job list could not be found: SAP, Globant, Walmart, TCS, PhonePe, Zomato, Zepto, Myntra.
  Many of their jobs arrive through LinkedIn, Naukri, Instahyre or Hirist anyway.
- Login needed (Superset, freelance marketplaces), government portals (notices and PDFs), staffing firms.

Remote job boards Remote OK, Remotive, Working Nomads, Jobspresso and Jobicy have few jobs open to India (about
15 a day between them, plus ~40 of Jobicy's newest 100); each costs one call per scan. YC jobs need a free YC
account to apply. Jooble, Careerjet and Adzuna use official APIs with a key in `.env` (Adzuna stays off in
`sources.yaml` until its app ID and key are there).

## Where data lives

Profiles, resumes and exports stay on this Mac in folders git ignores; jobs and subscriber data are in Turso:

| What | Where |
| --- | --- |
| Profiles | `config/profiles/<name>.yaml` (only `example.yaml` is committed) |
| Resumes | `private/resumes/` |
| Jobs, matches, run history | `private/jobs.db` (SQLite), or Turso when hosted (see Hosting) |
| Full list of each person's matches | `private/exports/<name>.csv` |
| Every collected job | `private/exports/all_jobs.csv` |
| Logs | GitHub Actions and Vercel logs; `private/logs/` for runs on this Mac |
| Match-quality labels | `tests/labels/<name>.csv` and `.jobs.jsonl` |
| Telegram token, your chat ID, Turso keys | `.env` here; GitHub repo secrets and Vercel env vars when hosted |

Run logs and AI call logs older than 30 days are deleted automatically. Jobs are kept.

## Delete someone's data

```sh
rm config/profiles/<name>.yaml private/resumes/<name>.*
uv run python -m src.main forget <name>
```

`forget` deletes their matches, AI call log, list export, labels and cached evaluation results. It refuses to run
while their profile still exists, because the next run would add them back.

## Check match quality

Each person labels 30–50 jobs; the AI has to rank them better than simple keyword overlap.

```sh
uv run python -m src.evaluate export <name>          # adds 50 jobs to tests/labels/<name>.csv (15 kept aside)
# fill in the `label` column: good, maybe or no
uv run python -m src.evaluate compare <name> --train  # use while changing prompts or rules
uv run python -m src.evaluate compare <name>          # the kept-aside jobs: use only to decide
```

When you change the prompt in `src/prompts.py`, bump `RUBRIC_VERSION`. AI results are cached per version, so a
comparison only calls the AI again after a change.
