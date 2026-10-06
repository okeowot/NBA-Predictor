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
- [x] `python -m ballknowledge.daily run`: refresh data, fetch ESPN's slate for yesterday, today and tomorrow, predict games that have not tipped off with live availability from the injury report, lock games that have, grade finals, publish `games/{date}.json`, `record.json`, `standings.json`, `model.json`, `meta.json` and the daily injury snapshot. Preseason games are skipped.
- [x] Predictions refresh on every run until tip-off, then freeze and are never rewritten. A game with no prediction at tip-off stays ungraded. Postponed games that vanish from ESPN are dropped; finished games are always kept.
- [x] Each game stores the injury statuses behind its prediction (`injuries`), so the status-to-probability guesses can be calibrated after a few weeks of results.
- [x] Live availability: `rotation_candidates()` lists the rotation players for each upcoming game; `availability_from_injuries()` maps ESPN's statuses to play probabilities (Out 0, Doubtful 0.1, Questionable 0.5, Day-To-Day 0.7, Probable 0.9; judgment values, not fitted).
- [x] Source lag fix: the hoopR data lands about 8am Eastern, so games finished in the last 7 days that it does not have yet are filled from ESPN's game summary (`espn_box.py`). The parser was checked against hoopR on a real game: every team and player stat matches.
- [x] `python -m ballknowledge.daily backfill --from --to`: flagged out-of-sample replay (model trained only on earlier seasons, availability as an injury report could know it). It never replaces a live prediction.
- [x] Workflows: `refresh.yml` (nine runs a day: a morning sweep, matinee runs, and one run shortly before each wave of tip-offs, plus an overnight grading sweep), `retrain.yml` (Mondays, promotes unless worse than best-ever by more than 0.0015), and `ci.yml`. They commit as `okeowot`. They only run once the repo has a `main` branch.
- **Gate (met):** a dry run over 2026-01-12 to 2026-01-18 reproduces the grades against an independent calculation from the history, `record.json` matches, and a rerun leaves picks unchanged and keeps a planted live prediction. 76 tests pass.

**Bug found and fixed on the way:** hoopR stores player ids as floats ("3934719.0") while ESPN's injury report uses "3934719", so injured players would never have matched and every player would have looked healthy. Ids are now plain digit strings, with a test.

**Known limitation, early-season totals:** in the first two weeks of a season the model projects totals about 2.8 points low on average (5.8 points below the book in 2026's opening weeks), because league scoring has risen from about 205 to 231 per game and the carried-over team ratings lag. A league-scoring feature did not fix it (bias got slightly worse), so it was dropped. Expect lopsided "under" leans on opening-week totals until a better fix; the over/under pick is about 50% either way.

## Phase 5: Player props (2-3 days)
- [x] Minutes first, then points, rebounds, assists and threes made, one model each (ridge + LightGBM averaged). PRA is the sum of the points, rebounds and assists projections, never modeled separately, and is published only if all three parts are.
- [x] Features, all prior-only: exponentially weighted averages of the player's own recent games (minutes, points, rebounds, assists, threes, shot attempts, turnovers, starter share), season-to-date averages, rest, position, plus game context from the game feature table: team and opponent ratings, pace, rest, back-to-backs, Elo gap, home court, and how much of the team's rotation is missing (which is what changes a player's usage).
- [x] Key players: the 5 with the most expected minutes per team (at least 15 expected and 5 prior games), taken from the teams' current ESPN rosters so season openers, trades and free agency are covered, excluding anyone the injury report makes less likely than a coin flip to play.
- [x] Rookies and new players (fewer than 5 prior games) are projected as the position average: the average line of rookies in their first five games at that position (guard, forward or center) among those who played rotation minutes. They only appear when a team has fewer than five proven rotation players (open slots are filled by veterans below the cutoff first, then rookies by salary), are labeled "position average", are graded against their own wider tolerance and counted separately. Walk-forward on 1,871 rookie games the position average beats the all-rotation average (minutes miss 5.3 vs 7.3, points 4.4 vs 5.8, rebounds 2.0 vs 2.2, assists 1.4 vs 1.7). The check conditions on the rookie playing rotation minutes, since they are only shown when slotted into the rotation.
- [x] Wired into the daily run: props are written for games that have not tipped off (refreshed until tip-off, then locked), graded from the box score after the game, and summarized in `props_record.json` and `props_model.json`. The weekly retrain also retrains props.
- [x] Grading: a prop is a **hit when the actual is equal to or higher than the projection**; a miss when it falls short; void if the player did not play (changed from "within the median error" at the owner's request). Because projections are expected values and stat lines are right-skewed, players reach theirs 44-51% of the time (walk-forward `reachRate`: points 45.5%, rebounds 45.5%, assists 44%, minutes 51%, PRA 46%).
- **Gate (met):** every published stat beats the naive recent-average baseline on MAE (by at least 1%) with RMSE no worse.

**Result (walk-forward 2015-2026, 257,525 rotation player-games, model vs. naive recent-average baseline, MAE):**

| Stat | Model | Baseline | Gain | Published | Tolerance (median error) |
|---|---|---|---|---|---|
| Minutes | 4.787 | 5.027 | +4.8% | yes | 3.84 |
| Points | 4.759 | 4.849 | +1.9% | yes | 3.95 |
| Rebounds | 1.978 | 2.001 | +1.2% | yes | 1.60 |
| Assists | 1.381 | 1.397 | +1.1% | yes | 1.07 |
| PRA (sum) | 6.142 | 6.298 | +2.5% | yes | 5.16 |
| Threes made | 0.886 | 0.881 | -0.7% | **no** | 0.69 |

Gains are modest, as with the NFL props. Threes made loses to the baseline on MAE (it is a small count that is mostly luck), so it is trained but not shown.

**Checks:** a placeholder row for a game not yet played gets exactly the features the played row gets (tested on 2025-12-20), so there is no train/serve skew; a game's own stats never reach its features; and PRA always equals the sum of its parts.

**Limits to know:** there are no market prop lines, so "hit" means "within the typical error", not "beat a sportsbook line". Props only exist for games that had not tipped off when the pipeline ran, so there is no props backfill. Opener props rely on the current rosters; every team currently has at least five proven rotation players, so rookies only show up when an injury opens a slot. Projections assume the player plays; blowout minutes and in-game injuries are not predictable.

## Phase 6: Frontend (3-4 days)
- [x] Layout, nav, dark/light/match-device theme, responsive, accessible (skip link, focus rings, reduced-motion and contrast support, color never used alone). NBA blue and red from the logo palette; team-colored code badges, with `LOGO_BASE` in `web/lib/site.ts` as the slot for logo files you have rights to.
- [x] Home (`/`): the date with games (today, else the next, else the latest), hero with the backtest numbers, a date strip, the day's record tiles, next tip-off, game cards with win-probability bars (sportsbook tick) and Hit/Miss/Push chips, "Teams I follow" and "Model differs from book" filters, a first-visit "How it works" dialog. Before the season it shows the first scheduled game instead of a blank page.
- [x] `/day/[date]`, `/games/[id]` (win probability vs the book, picks, injury report panel with statuses, player projections with actuals and hit/miss once graded), `/picks` (last 10 game days plus an archive by month), `/standings` (by conference, play-in line), `/teams` and `/teams/[code]` (net/offensive/defensive rating and pace with ranks, four factors and threes offense and defense, leaders, recent results and upcoming games with our pick), `/model` (backtest vs the book, same-games comparison, calibration, by season, props, honest caveats), `/about`.
- [x] An early-season note on days within two weeks of the opener (totals run low, picks differ from the book more).
- [x] New published files: `schedule.json` and `teams.json` (see SCHEMA.md). Everything is static pages built from the JSON; each data refresh commit redeploys.
- **Gate:** all routes render from real JSON and from replayed data; no horizontal overflow on any route at phone width (checked on all nine route types at 377 px); lint, type-check and production build pass.
- **Lighthouse (production build, this machine):** accessibility 100, best practices 100, SEO 100 on every page. Performance: desktop 99, mobile with no throttling 100 (first paint and largest paint 1.3 s), and 73-81 under Lighthouse's simulated slow-4G plus 4x CPU slowdown (largest paint 4.7-5.5 s). In a real browser the standings page paints in 188 ms and loads in 65 ms. The simulated-mobile number is below the 90 target; the page weighs about 650 KB (mostly React and Next runtime) and prefetching is turned off on every link to keep it from loading extra pages.

**Preview data:** the site was checked against replayed 2026 playoff games, demo props and live predictions for the October 22 opening slate, in a local folder outside the repo (`BALLKNOWLEDGE_DATA_DIR` points the build at it). None of that replay data is committed, so the real site starts empty and fills as the pipeline runs.

**Last season's props (replay).** `python -m ballknowledge.daily props-backfill --season 2026` replays 2025-26: for each of 1,322 games, projections from models trained only on earlier seasons, for each team's top 5 rotation players who played, graded from the box scores. 13,180 graded lines per stat: points reached 46.7%, rebounds 46.1%, assists 45.5%, PRA 47.3%, minutes 51.9%, in line with the backtest. Replays carry `"backfill": true`, contain no voids (every listed player played), and start from a player's sixth game. They are compact JSON (about 11 MB for the season). **Real sportsbook lines (last season).** ESPN publishes DraftKings player prop lines (`propBets`), one snapshot per game: 81 of 85 playoff games, 2 of 6 play-in games and 11 of 1,231 regular-season games had them (94 games, 6,594 lines), and none are posted yet for upcoming games. `daily pull-lines --season 2026` downloads them (cached locally), the replay then projects every rotation player the book posted a line for (not only the top 5) and attaches the book's `line` to each prop row. Result on 5,067 matched lines (`props_vs_book.json`):

| Stat | Lines | Our miss | Book's miss | Our side wins | Big disagreements |
|---|---|---|---|---|---|
| Points | 1,402 | 4.95 | 4.68 | 48.6% | 46.9% (450) |
| Rebounds | 1,325 | 2.06 | 2.05 | 54.8% | 56.1% (335) |
| Assists | 1,159 | 1.50 | 1.52 | 56.0% | 56.3% (142) |
| Pts + reb + ast | 1,181 | 6.48 | 6.26 | 49.9% | 49.4% (312) |
| All four | 5,067 | | | 52.1% (4,821 decided) | |

Plainly: the book is better on points and PRA, about equal on rebounds, and slightly worse than us on assists; across all four stats our side wins 52.1%, right at the 52.4% break-even, so there is no demonstrated edge. Rebounds and assists look better (55-56%) but that is one playoff run, the lines are correlated within games and players, and a single snapshot. Our projections are means while lines sit nearer the median, so we lean over far more often than the book does (61% of points lines versus 46% that went over), which depresses the points result.

**Season browser (added after launch).** Last season (2025-26) is published in full: 1,322 games over 212 days, each with a replayed pick from a model trained only on earlier seasons (replays are labeled everywhere). Standings, schedule, team ratings and record are now per season under `seasons/{season}/`, with a season toggle on Picks, Standings and Team pages. The Picks page lets you choose the window: day, 2 days, 3 days, week (Monday to Sunday), month or the whole season, with earlier/later navigation. Windows up to 3 days show full game cards; longer ones show a compact table with date separators (the whole-season table lists all 1,322 games; about 180 KB compressed). 2,084 static pages build in about a minute. The window logic has its own tests (`npm test`, also run in CI).

**Not built:** highlights (the NFL site had ESPN clips; our pipeline does not fetch them) and team charts.

## Phase 7: Ship (1 day)
- [x] Data license checked: hoopR NBA data is CC BY 4.0 (`LICENSE.md`; GitHub shows "other" because the repo also carries a template `LICENSE`). Commercial use is allowed with attribution, a license link and a note that we changed the data. The footer and About page now say so.
- [x] Attribution and disclaimers: "unaffiliated with the NBA, ESPN or any sportsbook", "not betting advice", team names used for identification only, no logos bundled.
- [x] Failure alerts: a failed refresh or retrain opens (or adds to) one GitHub issue, which GitHub emails to the repo owner, and the next good run closes it. The stale-data banner now appears after 36 hours without a refresh.
- [x] Operations notes in the README (what runs when, what to do on failure, Vercel setup, Actions minutes).
- [x] Rehearsals before shipping: (1) a fresh clone with no cache and no local files passes the 70 offline tests, completes a full `daily run` from scratch (downloads the data itself) and builds the web app, changing only `web/data` files; (2) the whole pipeline run as of opening-day morning (2026-10-22) predicted 14 games, wrote 14 props files and the injury snapshot, and a second run after tip-off left the frozen prediction untouched.
- [ ] Push to GitHub as `main` (starts the scheduled jobs and gives Vercel its production branch).
- [ ] Vercel production deploy checked (done by the user in the dashboard).
- **Gate:** live URL; one full week runs unattended. This can only be confirmed once the regular season starts (opening night is 2026-10-20), so the gate stays open until the first week of results is in.

## Risks
| Risk | Mitigation |
|---|---|
| No free historical closing lines or injuries | Closing lines exist from 2020 only and ESPN keeps no injury history: the backtest uses box-score availability and compares with the book on 2020+ games; live injury snapshots are saved daily |
| Late scratches change the game | Freeze as late as the injury report allows; show a pending-status flag |
| Feature leakage | Automated leakage test, walk-forward only |
| ESPN's unofficial feed changes | Schema validation, alerts, cached fallback |
| Load management and playoff rotations | Season-stage features; score postseason separately |
