# Data contract (pipeline → web)

The pipeline (`python -m ballknowledge.daily run`) writes these JSON files; the web app only reads them.
Change a shape here first, then in `web/lib/types.ts` and the pipeline validator.

Probabilities are 0–1 floats. Times are ISO 8601 UTC (`2026-10-22T23:30Z`). Team codes are the ESPN abbreviations
(`BOS`, `NYK`, `GS`, ...); the pipeline normalizes relocated and renamed franchises to the current code.

There are no ties and no weeks. Games are grouped by **date**, the US Eastern calendar date of tip-off.

## `games/{YYYY-MM-DD}.json`

```jsonc
{
  "season": 2027,                          // the season's ending year (2026-27 → 2027)
  "date": "2026-10-22",
  "generatedAt": "2026-10-22T14:00:00Z",
  "games": [                               // sorted by tip-off
    {
      "id": "2026-10-22_BOS_NYK",         // {date}_{away}_{home}
      "tipoff": "2026-10-22T23:30Z",
      "seasonType": "regular",            // preseason | regular | playin | playoffs
      "away": "BOS",
      "home": "NYK",
      "status": "scheduled",              // scheduled | live | final
      "prediction": {                     // null if the game had no prediction at tip-off (never graded)
        "modelVersion": "20261022_120000",// or "backfill_2027"
        "frozenAt": "2026-10-22T21:30:00Z",   // last refresh; locked at tip-off
        "homeWinProb": 0.54,
        "projectedScore": { "away": 112.3, "home": 114.1 },
        "spread": { "pick": "BOS", "line": 2.5, "prob": 0.51 },   // null if no book line; line is for the pick;
                                                                  // prob = chance the pick covers (>= 0.5)
        "total": { "pick": "over", "line": 224.5, "prob": 0.52 }, // null if no book line
        "backfill": true                  // present only on replayed predictions
      },
      "book": {                           // sportsbook snapshot at the last pre-tip-off refresh; null if none
        "homeWinProb": 0.55,              // no-vig implied, may be null
        "spreadHome": -2.5,               // home team's quoted line: -2.5 = home favored
        "total": 224.5,
        "provider": "DraftKings",         // the book ESPN quoted; only on games saved from this field on, absent on older games and replays
        "asOf": "2026-10-22T21:30:00Z"
      },
      "result": null,                     // set once final
      // "result": {
      //   "score": { "away": 108, "home": 111 },
      //   "grades": { "winner": "hit", "spread": "miss", "total": "push" }   // hit | miss | push; a grade is null
      // }                                //   if that pick didn't exist; `grades` is null if there was no prediction
      "injuries": [                       // rotation players on the injury report when the prediction was frozen
        { "team": "BOS", "player": "Jayson Tatum", "status": "Out" }   // Out | Doubtful | Questionable | Day-To-Day
      ]
    }
  ]
}
```

A game with a `"sample": true` flag on its file is placeholder data and is never counted or shown as a real pick.
The book is evaluation-only: it is stored for comparison and grading and is never a model input.

## `injuries/{YYYY-MM-DD}.json`

A daily snapshot of ESPN's injury report (`site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries`), saved
every day so we build our own history (ESPN only serves the current report).

```jsonc
{ "date": "2026-10-22", "capturedAt": "2026-10-22T21:30:00Z",
  "players": [ { "team": "BOS", "playerId": "espn:3917376", "player": "Jayson Tatum",
                 "status": "Out", "note": "..." } ] }   // status: Out | Doubtful | Questionable | Day-To-Day | Probable
```

## `props/{gameId}.json`

One file per game (the id is `{date}_{away}_{home}`), read only by `/games/[id]`. Written for games that haven't
tipped off, refreshed until tip-off, then locked. Only games that had a file at tip-off are ever graded.
Key players per team: the 5 with the most expected minutes (at least 15 expected and 5 prior games), picked from the
team's current ESPN roster (so openers, trades and free agency are covered), excluding anyone the injury report makes
less likely than a coin flip to play (Out, Doubtful). If a team has fewer than 5 such players, open slots are filled by
veterans below the cutoff who still play, then by rookies and new players (fewer than 5 prior games, highest salary
first) who are shown at the average for their position and marked `"basis": "position average"`.

```jsonc
{
  "gameId": "2026-10-22_BOS_NYK",
  "modelVersion": "20261022_120000",
  "frozenAt": "2026-10-22T21:30:00Z",
  "backfill": true,                     // only on replays (see below)
  "props": [
    { "player": "Jalen Brunson", "playerId": "espn:3934672", "team": "NY", "position": "G",
      "stat": "pts",                    // min | pts | reb | ast | pra (fg3m is trained but not published)
      "projection": 27.4,               // expected value given he plays
      "basis": "model",                 // model | position average (rookie or new player, no usable history)
      "line": 24.5,                     // the sportsbook's over/under line (DraftKings via ESPN), only when one was posted (pts, reb, ast, pra)
      "actual": null,                   // set once the box score is published
      "grade": null }                   // null | "hit" | "miss" | "void"
  ]
}
```

**Grading rule:** a prop is a **hit when the actual is equal to or higher than the projection** (the player reaches it), a
miss when it falls short, and void when the player has no box-score row (did not play). There are no market prop lines in
our data. Projections are expected values and stat lines are right-skewed, so players reach theirs somewhat less than half
the time (the walk-forward backtest records the rate per stat as `reachRate`: points 45.5%, rebounds 45.5%, assists 44%,
minutes 51%). PRA is the sum of the points, rebounds and assists projections, never modeled separately. A stat is published only
if its walk-forward MAE beats the naive recent-average baseline by at least 1% and its RMSE is no worse; PRA also needs
all three parts published.

**Replays (`"backfill": true`).** Past seasons' props are replayed with models trained only on earlier seasons, using
each player-game's prior-only features, for each team's top rotation players *who played* (so a replay never contains a
void). They are flagged and counted separately from live props.

## `seasons/{season}/props_record.json` and `props_model.json`

```jsonc
// seasons/{season}/props_record.json: graded props for that season, per stat
{ "updatedAt": "...", "season": 2027,
  "byStat": { "pts": { "hit": 40, "miss": 38, "void": 5, "hitRate": 0.51, "mae": 4.6 } },
  "byStatNew": {} }   // same shape, for position-average rows only

// props_model.json: walk-forward 2015-2026 backtest vs. the naive recent-average baseline
{ "version": "20261006_042936", "published": ["ast", "min", "pra", "pts", "reb"],
  "rookie": { "n": 1871, "mae": { "pts": 4.44 }, "baselineMae": { "pts": 5.79 }, "reachRate": { "pts": 0.436 } },
  "stats": { "pts": { "n": 257525, "model": {"mae": 4.759, "rmse": 6.094}, "baseline": {"mae": 4.849, "rmse": 6.218},
                      "maeGain": 0.019, "reachRate": 0.455, "publish": true } } }
```

## `seasons/{season}/props_vs_book.json`

Where the book posted player lines, how the model's projections compare. DraftKings lines via ESPN's `propBets` feed: one snapshot per
game; ESPN has them for playoff games and almost none for the regular season, and none for upcoming games until shortly before.

```jsonc
{ "season": 2026, "source": "DraftKings via ESPN", "games": 94, "lines": 5067, "updatedAt": "...",
  "stats": { "pts": { "n": 1402, "maeModel": 4.95, "maeBook": 4.68,   // average miss of our projection / of the line vs the actual
                      "bookOverRate": 0.463, "modelLeansOver": 0.61,   // share of decided lines that went over / where our projection is above the line
                      "sideAccuracy": 0.486, "sideGames": 1365,        // how often the side we favor won (pushes left out)
                      "bigGapAccuracy": 0.469, "bigGapGames": 450 },   // same, where we differ from the line by 10% of it or more
             "all": { "n": 5067, "sideAccuracy": 0.521, "sideGames": 4821 } } }
```

## `seasons.json` and `seasons/{season}/`

Per-season files live under `seasons/{season}/` (the season is the ending year: 2026 is 2025-26): `record.json`, `standings.json`,
`schedule.json` and `teams.json`. `seasons.json` is the index the site uses for its season toggle.

```jsonc
{ "current": 2027, "seasons": [ { "season": 2027, "label": "2026-27", "gameDays": 0 }, { "season": 2026, "label": "2025-26", "gameDays": 212 } ] }
```

The current season is the one the record and standings describe, even before it has games (every team 0-0). A past season
appears once its games are published; last season's are replays (see `backfill` in the pipeline). `teams.json` exists only for seasons
with regular-season games, so before the new season starts the site shows the latest season that has ratings and says so.
The shapes below are unchanged; only the paths moved.

## `seasons/{season}/record.json`

```jsonc
{
  "updatedAt": "2026-10-23T04:00:00Z",
  "season": 2027,
  "backfilledGames": 0,
  "overall": { "winner": {"hit":0,"miss":0,"push":0}, "spread": {...}, "total": {...} },
  "byMonth": { "2026-10": { "winner": {...}, "spread": {...}, "total": {...} } }
}
```

Regular-season games only; playoffs and play-in are tracked in a separate `postseason` block of the same shape.

## `seasons/{season}/standings.json`

```jsonc
{ "season": 2027, "updatedAt": "...", "teams": [ { "team": "BOS", "conference": "East", "w": 3, "l": 0, "pf": 340, "pa": 301 } ] }
```

## `model.json`

Copied from the champion model's metadata after each retrain.

```jsonc
{
  "champion": "20261022_120000",
  "trainedOnGames": 0,
  "featureCount": 0,
  "backtest": {
    "seasons": "2015-2026", "games": 0,
    "logLoss": 0, "brier": 0, "winnerAccuracy": 0,
    "bookWinnerAccuracy": null, "bookLogLoss": null,   // null if no historical book lines were available
    "atsWinRate": null, "ouWinRate": null, "breakEven": 0.524,
    "calibration": [ { "bin": "0.5-0.6", "predicted": 0.551, "actual": 0.566, "n": 0 } ],
    "bySeason": [ { "season": 2015, "games": 0, "logLoss": 0, "winnerAccuracy": 0 } ]
  },
  "drift": { "psiMax": 0, "flagged": [] }
}
```

## `seasons/{season}/schedule.json`

Every game of the season (played and upcoming) in compact form, for team pages and the date strip. The id matches the
game's `games/{date}.json` entry when a prediction file exists.

```jsonc
{ "season": 2027, "updatedAt": "...",
  "games": [ { "id": "2026-10-22_BOS_NYK", "date": "2026-10-22", "tipoff": "2026-10-22T23:30:00Z", "away": "BOS", "home": "NY",
               "seasonType": "regular",       // regular | playin | playoffs
               "status": "scheduled",         // scheduled | final
               "score": null } ] }            // { "away": 108, "home": 111 } once final
```

## `seasons/{season}/teams.json`

Season-to-date team ratings for the latest season with games (regular season only). Ranks are among the 30 teams,
1 = best. Ratings are per 100 possessions. Offense stats are the team's own; `d_*` are what opponents did against it.

```jsonc
{ "season": 2026, "updatedAt": "...",
  "teams": { "BOS": {
    "gp": 82, "w": 56, "l": 26, "pts": 116.4, "oppPts": 108.5,
    "ortg": 117.2, "drtg": 109.3, "net": 7.9, "pace": 98.0,
    "efg": 0.554, "tov": 0.111, "orb": 0.29, "ftr": 0.211, "fg3p": 0.367, "fg3r": 0.467,
    "d_efg": 0.52, "d_tov": 0.12, "d_orb": 0.27, "d_ftr": 0.2, "d_fg3p": 0.35, "d_fg3r": 0.43,
    "ranks": { "net": 3, "ortg": 2, "drtg": 4, "efg": 11, "tov": 1, "orb": 6, "ftr": 30, "fg3p": 7, "d_efg": 5, "d_tov": 9, "d_orb": 12, "d_ftr": 8, "d_fg3p": 6 },
    "leaders": { "pts": [ { "player": "Jaylen Brown", "playerId": "espn:3917376", "value": 28.7, "gp": 71 } ], "reb": [], "ast": [] } } } }
```

Leaders are the top three per game among players with at least a quarter of the team's games.
