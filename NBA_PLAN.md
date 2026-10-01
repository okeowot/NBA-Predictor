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
- [x] Source check. Primary: sportsdataverse `hoopR-nba-data` repo (ESPN-derived team and player box scores and schedules, 2002 to present, parquet on raw.githubusercontent.com, so GitHub Actions can fetch it). Not stats.nba.com (blocks cloud IPs).
- [x] Load 2002 to present (2005-2014 is burn-in for a 2015 backtest). Raw files cached under `pipeline/cache` (gitignored); processed tables: `games`, `team_games`, `player_games`, `schedule`.
- [x] ESPN client (`espn.py`): scoreboard with book lines (spread, total, no-vig win probability from the moneyline) and the injury report. Retries, shape validation, fails loudly.
- [x] Daily injury snapshot saved to `web/data/injuries/` (first one 2026-10-01). `injuries.yml` runs it daily once the repo has a `main` branch.
- [x] Team-code normalization (NJ to BKN, SEA to OKC); All-Star, exhibition and international sides filtered out.
- [x] Closing lines: the source has them from July 2020 only (7,930 games). The book comparison covers 2020 onward; the 2015-2025 backtest runs without a book before that.
- [x] DNP reasons exist from about 2015. Most DNPs are "coach's decision" (85%), so "injured" versus "bench" needs care in phase 2.
- **Gate (met):** one command refreshes everything (`python -m ballknowledge.data refresh`, about 2 minutes first time); 32,176 completed games since 2002, 28,368 since 2005 (the earlier "about 30,000" estimate was a bit high); 23 tests pass. Known gaps: a few regular-season games are missing from the source (2013: 1,224 of 1,230; 4 of 2026's 1,326 scheduled games), which does not matter for training.

## Phase 2: Features (3-4 days)
- [x] Team ratings, exponentially weighted (half-life 10 games, plus 4 for the key stats) and carried across seasons: offensive and defensive rating, pace, margin, win rate.
- [x] Four factors for offense and defense: eFG%, turnover rate, rebound rate, free-throw rate, **plus 3P% and 3-point attempt rate** (the 3-point features are in; phase 3 decides whether they earn their place).
- [x] Margin-of-victory Elo (K 20, home court 100, 25% regression to the mean each season).
- [x] Schedule context: rest, back-to-back, 3-in-4 and 4-in-6 (games in the last 3 and 6 days), road-trip and home-stand length, travel miles (this game and the last four), time-zone shift, altitude (Denver, Utah), neutral site, season day, postseason, games played and win % to date, and last season's net rating as a prior.
- [x] Player-availability layer: each player's Game Score per minute (shrunk toward the league rate) times expected minutes gives a value above an average player. For each team-game we sum the value of the rotation players who are available versus missing, and flag star absences. The rotation is the players who appeared earlier this season in the team's last 12 games, so long-term injuries are absorbed by the team ratings and last season's departed players never look "missing".
- [x] 128 features (the plan said about 90; phase 3 can prune). Sportsbook lines kept as `book_*` evaluation columns only and never in the feature list (tested).
- [x] Leakage test: rebuild a date with every later score, box score and game removed; that date's features are identical. Runs on four dates across 2019-2025.
- **Gate (met):** leakage test passes; feature table saved (`python -m ballknowledge.features build`, about 1 minute); no NaN holes beyond the documented ones (a team's first season for `prev_net`, and each team's first 3 games of a season for the player features).
- **Sanity:** Elo alone picks 65.8% of winners since 2010. Correlation with the home margin: Elo 0.40, rolling net rating 0.40, available-roster value 0.34. An away back-to-back is worth about 1.9 points to the home team; a missing home star swings the margin about 4.7 points.
- **Training versus live availability:** in training, a player counts as available if he played. For an upcoming game, `rotation_candidates()` lists the players that need an availability from the injury report (Out is 0, Questionable and Day-To-Day are fractional). Phase 4 builds that mapping.

## Phase 3: Models and backtest (3-4 days)
- [x] Win probability: logistic regression + LightGBM, averaged. Margin and total: ridge + LightGBM. Linear strengths and tree settings chosen on 2011-2014 folds only, so the 2015+ test stays untouched.
- [x] Walk-forward backtest 2015-2026 (season N trained on seasons before N only; 14,440 regular-season games). Reported: log loss, accuracy, Brier, 9-bin calibration, ATS and O/U win rates, all compared to the sportsbook where lines exist (2020 onward, 7,309 games). Postseason is scored separately.
- [x] Model registry (versioned artifacts, `champion.json`, last 3 versions kept, committed so the retrain job can persist state). Promote unless log loss is worse than best-ever by more than 0.0015. PSI drift check on inputs.
- **Gate (met):** 67.2% winners, log loss 0.6035, calibration within about 2 points of the diagonal in every bin that matters, ATS 50.1% (no betting edge claimed).

**Result (walk-forward 2015-2026, regular season, availability as an injury report could know it):**

| | Model | Sportsbook (2020-2026 games) |
|---|---|---|
| Winner accuracy | 67.2% | 68.0% (model 67.0% on the same games) |
| Log loss | 0.6035 | 0.5966 (model 0.6076 on the same games) |
| Margin RMSE | 13.08 | 13.45 (model 13.68 on the same games) |
| Total RMSE | 18.63 | 18.03 (model 18.69 on the same games) |
| ATS / O/U win rate | 50.1% / 49.7% | break-even is 52.4% |

The market-independent model is about 0.011 log loss behind the book on the same games, close to the NFL's 0.02 gap. Postseason: 64.4%, log loss 0.634.

**What drives it (linear ensemble ablations, log loss):** removing the player-availability features costs 0.011 (0.6140 vs 0.6029), removing Elo costs 0.0015, removing the 3-point features costs 0.0006 (kept). The LightGBM half adds about 0.001 over linear alone.

**Availability honesty check.** The first backtest counted everyone who played as available, which is hindsight. Re-running with only what an injury report could know (healthy scratches count as available; injured, rest, illness and suspended players are out) costs 0.0017 log loss (0.6017 to 0.6034) and the ATS rate drops from 51.9% to 50.1%, so the small ATS edge was hindsight. The champion is trained on the report-like version because that matches live use. Live accuracy will still be somewhat lower than the backtest when statuses are uncertain (Questionable, Day-To-Day), which we cannot backtest because ESPN keeps no injury history.

**Drift:** the newest 300 regular-season games versus the same stretch of the previous five seasons flags league-style features (3-point attempt rate, rebounding, turnovers, team ratings). That is real change in how the league plays, and it supports the weekly retrain.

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
