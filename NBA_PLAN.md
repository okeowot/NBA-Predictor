# Ball Knowledge build plan (NBA predictions, graded in public)

Rule: finish each phase's **Gate** before starting the next. One git branch per phase. Check items off as we go.
Brand: name **Ball Knowledge**, colors from the NBA logo palette (blue `#17408B`, red `#C9082A`, white). No NBA logos or team logos are bundled.

## Repo layout

```
NBA-Predictor/
  pipeline/            # Python package `ballknowledge`: data, features, models, grading
    src/ballknowledge/ # data.py, espn.py, features.py, models.py, backtest.py, daily.py, props.py, ids.py
    tests/
  web/                 # Next.js (App Router, TS, Tailwind): its own site and its own Vercel project
    data/              # JSON emitted by the pipeline (see SCHEMA.md)
  .github/workflows/   # cron: refresh (daily), retrain (weekly), ci
  NBA_PLAN.md
```

Data contract between the halves is JSON only. The web app never runs Python. Games are keyed by date, not week.

## Differences from the NFL build

- 82-game season, daily slate: ids are `{date}_{away}_{home}`, UI has a date strip instead of a week selector.
- Star availability drives results (injuries, rest, load management): injury data is a core input, not an add-on.
- Back-to-backs, 3-in-4 and travel matter: schedule-density features are required.
- Sportsbook lines are evaluation-only, never a model input (same decision as the NFL).

## Phase 0: Setup and contracts (0.5 day)
- [x] Branch `nba-phase-0-setup`. New repo `okeowot/NBA-Predictor`, commits as `okeowot`.
- [x] `pipeline`: venv, package `ballknowledge`, pytest hello-world.
- [x] `web`: Next.js (TS, Tailwind, App Router), NBA blue/red theme, light/dark.
- [x] JSON contract written in `web/data/SCHEMA.md`, mirrored in `web/lib/types.ts`.
- [ ] New Vercel project connected to the repo (done by the user in the Vercel dashboard).
- **Gate:** both projects run hello-world; schema reviewed.

## Phase 1: Data (2 days)
- [ ] Check the data sources first: sportsdataverse/hoopR data releases (schedules, box scores, play-by-play) for 2005 to present, ESPN NBA scoreboard for live scores and lines, and whether historical closing lines are available and licensed. Report findings before committing to a source. Avoid stats.nba.com (blocks cloud IPs).
- [ ] Load 2005 to present (2005-2014 is burn-in for a 2015 backtest). Cache as parquet.
- [ ] ESPN client: scoreboard, lines, injuries (`site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries`, current report only). Retries, shape validation, fail loudly.
- [ ] Save a daily injury snapshot from day one (we build our own history). Infer past absences from box scores for training.
- [ ] Team-code normalization for relocated and renamed franchises.
- **Gate:** tests pass; one command refreshes all data; about 30,000 completed games since 2005.

## Phase 2: Features (3-4 days)
- [ ] Per team-game rolling and EWMA stats from prior games only: offensive and defensive rating, pace, net rating.
- [ ] Four factors, offense and defense: eFG%, turnover rate, rebound rate, free-throw rate, **plus 3P% and 3-point attempt rate**. Keep the 3-point features only if they help in the backtest.
- [ ] Elo with margin of victory, carried across seasons with regression to the mean.
- [ ] Schedule context: rest days, back-to-back, 3-in-4, 4-in-6, road-trip length, travel distance, timezone, altitude (Denver), home court.
- [ ] Player-availability layer: rolling player value, expected-minutes weighting, value of players expected to play versus missing, star-out flags.
- [ ] Season-stage features (early-season uncertainty, late-season resting).
- [ ] About 90 features. Sportsbook lines kept as `book_*` evaluation columns only. Leakage test: no feature uses data from the predicted game or later.
- **Gate:** leakage test passes; feature table saved; no NaN holes beyond documented cases.

## Phase 3: Models and backtest (3-4 days)
- [ ] Win probability: logistic regression + LightGBM, averaged. Margin and total: ridge + LightGBM.
- [ ] Walk-forward backtest 2015-2025 (season N trained on seasons before N only). Report log loss, accuracy, Brier, 8-bin calibration, ATS and O/U win rates, all compared to the sportsbook where lines exist.
- [ ] Model registry (versioned artifacts, `champion` pointer). Promote only if log loss is within 0.0015 of best-ever. PSI drift check.
- **Gate (honest targets):** about 65-68% winners, log loss about 0.59-0.62, calibration near the diagonal. Do not expect ATS above 52.4%. If the backtest looks too good, hunt for leakage (injury data especially).

## Phase 4: Daily pipeline and grading (2 days)
- [ ] `predict`, `lock`, `grade`, `publish` run daily. Predictions freeze before tip-off after the latest injury report, and are never rewritten.
- [ ] Flagged backfill for games played before launch.
- [ ] GitHub Actions: `refresh.yml` several times a day in season, `retrain.yml` weekly, `ci.yml`. Workflows commit as `okeowot` (Vercel blocks unrecognized authors).
- **Gate:** a dry run over a past week reproduces the grades; a rerun leaves frozen picks unchanged.

## Phase 5: Player props (2-3 days)
- [ ] Minutes projection first, then points, rebounds, assists, threes made. PRA is the sum of the three projections, not modeled separately.
- [ ] Backtest MAE against a naive rolling-average baseline. Publish only stats that beat it, with labeled uncertainty.
- [ ] Grading: hit when the actual lands within the backtest median absolute error of the projection (about 50% expected).
- **Gate:** MAE beats baseline.

## Phase 6: Frontend (3-4 days)
- [ ] Layout, nav, dark/light, responsive, accessible.
- [ ] Home: record card (winners, spread, over-under), next tip-off hero, date strip, game cards with win-prob bars and Hit/Miss/Push chips, "differs from book" filter, "Teams I follow".
- [ ] `/games/[id]` with injury-impact panel and player projections; `/picks`, `/standings` (by conference), `/teams/[code]`, `/model`, `/about`.
- [ ] Teams show team-colored code badges; `LOGO_BASE` in `web/lib/site.ts` is the slot for logo files the user has rights to.
- **Gate:** Lighthouse 90+ on perf and a11y; works at phone width; all routes render from real JSON.

## Phase 7: Ship (1 day)
- [ ] Deploy to Vercel (separate project). Attribution for data sources; "unaffiliated with the NBA/ESPN/sportsbooks", "not betting advice".
- [ ] Cron failure notification; stale-data banner.
- **Gate:** live URL; one full week runs unattended.

## Risks
| Risk | Mitigation |
|---|---|
| No free historical closing lines or injuries | Check in phase 1; fall back to box-score absences and evaluate without the book |
| Late scratches change the game | Freeze as late as the injury report allows; show a pending-status flag |
| Feature leakage | Automated leakage test, walk-forward only |
| ESPN's unofficial feed changes | Schema validation, alerts, cached fallback |
| Load management and playoff rotations | Season-stage features; score postseason separately |
