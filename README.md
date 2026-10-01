# Ball Knowledge

NBA game predictions (win probability, projected score, spread and total picks), made before tip-off and graded in public.

- `pipeline/`: Python package `ballknowledge` (data, features, models, grading). Writes JSON.
- `web/`: Next.js site. Reads JSON from `web/data`; contract in `web/data/SCHEMA.md`.
- `NBA_PLAN.md`: the phased build plan.

```bash
# pipeline
cd pipeline && python -m venv .venv && .venv/Scripts/python -m pip install -e . && .venv/Scripts/python -m pytest

# web
cd web && npm install && npm run dev
```

Not affiliated with the NBA, ESPN or any sportsbook. Not betting advice.
