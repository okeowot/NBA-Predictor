# Ball Knowledge

NBA game predictions (win probability, projected score, spread and total picks, player projections), made before tip-off and graded in public.

- `pipeline/`: Python package `ballknowledge` (data, features, models, props, daily pipeline). Writes JSON.
- `web/`: Next.js site. Reads JSON from `web/data`; the contract is in `web/data/SCHEMA.md`.
- `NBA_PLAN.md`: the phased build plan, with results and limits for each phase.

```bash
# pipeline
cd pipeline && python -m venv .venv && .venv/Scripts/python -m pip install -e . && .venv/Scripts/python -m pytest -m "not live"

# one full daily run (downloads data on first use, about 2 minutes)
.venv/Scripts/python -m ballknowledge.daily run

# web
cd web && npm install && npm run dev
```

## How it runs

Everything is automatic once the repo is on GitHub with a `main` branch and the site is connected to Vercel.

| Job | When | What it does |
|---|---|---|
| `refresh.yml` | 9 times a day (a morning sweep, matinees, and one run before each wave of tip-offs, plus an overnight grading sweep) | `python -m ballknowledge.daily run`: refreshes data, predicts games that have not tipped off, locks the ones that have, grades finals, writes props, saves the injury snapshot, and commits `web/data`. |
| `retrain.yml` | Mondays | Walk-forward backtest, registers a new model (promoted unless meaningfully worse), retrains props, commits `pipeline/models`. |
| `ci.yml` | Every push and pull request | Offline tests, web lint and build. |

Each data commit redeploys the site on Vercel (static pages built from the JSON). Commits are made as `okeowot` because Vercel blocks unrecognized authors.

**If something fails:** a failed refresh or retrain opens (or adds to) a GitHub issue, which GitHub emails to the repo owner, and closes it after the next good run. The site also shows a "data may be out of date" banner when `meta.json` is more than 36 hours old. To run a job by hand: GitHub, Actions, pick the workflow, Run workflow.

**Vercel:** import the repo, set the Root Directory to `web`, and leave the framework on Next.js. The production branch is `main`. No environment variables are needed.

**GitHub Actions minutes:** the refresh job runs about 9 times a day at roughly 5 minutes each, which is about 1,350 minutes a month, plus about an hour for the weekly retrain. A private repo on the free plan gets 2,000 minutes a month. If that gets tight, remove some of the cron lines in `refresh.yml`.

## Data and attribution

- Box scores, schedules and closing lines: [hoopR NBA data](https://github.com/sportsdataverse/hoopR-nba-data) by the SportsDataverse project, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We changed it (ratings, rest and availability features; the lines are used only to grade the model). The site credits it in the footer and on the About page.
- Live scores, sportsbook lines, rosters and the injury report: ESPN's public feeds. These are unofficial endpoints with no guarantee; the pipeline validates every response and fails loudly if the shape changes.

Not affiliated with the NBA, ESPN or any sportsbook. Not betting advice. No team logos are bundled; `LOGO_BASE` in `web/lib/site.ts` is the slot for logo files you have rights to.
