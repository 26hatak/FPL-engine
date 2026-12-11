# The model team

The model's own FPL team, run in public. `src/model_team.py` writes one file per
gameweek, `gwNN.json`: squad, starting XI, bench order, captain, vice-captain,
transfers, hits, bank and each player's xP, all decided before the deadline.

- **Who decides:** GitHub Actions, in two stages. The daily job's first run
  within 48 hours of a deadline writes an early decision (`"stage": "early"`),
  the fallback. An hourly check (`.github/workflows/deadline.yml`) starts one more run
  1-4 hours before the deadline: fresh FPL snapshot (team news: status, chance
  of playing), rebuilt predictions, and the final decision (`"stage": "final"`,
  with a `revised` note). Mirror the real team after the final one. No human edits. Files are never changed after their deadline;
  the commit time is the proof that the picks came before the matches. Before a
  deadline a decision can be re-made only by re-running the same algorithm
  (`python src/model_team.py --redecide "reason"`); the file then has a
  `revised` field (first version's time, reason) and git keeps both versions.
- **The real FPL team (the mirror):** the same moves are entered by hand on a
  real FPL team, so it has an official rank. Its team ID goes in `config.json`
  (`fpl_entry_id`). If the mirror is ever late or differs, the paper team here is
  the record.
- **Scoring:** `build_tables()` (run by `build_all.py`) scores each finished
  gameweek with FPL's rules: auto-subs, captain/vice-captain, −4 per hit.
