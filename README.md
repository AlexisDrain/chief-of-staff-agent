# Pattern Coach

A coding-practice tutor that remembers your habits: which topics you find hard, the mistakes
you repeat and the help that worked. Memory is built with Cognee, and the repo is built with Entire.

## Run it

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in.
On Windows, set `PYTHONUTF8=1` first.

```
uv sync
uv run python -m pattern_coach load
uv run python -m pattern_coach ask "What should I practice next, and why?"
uv run python -m pattern_coach record attempt "Subsets" --topic backtracking --result "got stuck" --mistake "did not undo a choice"
uv run python -m pattern_coach record feedback "Drawing the call tree helps me"
```

`load` remembers two sources: `data/topic_notes.md` (how topics build on each other) and
`data/attempts.json` (the history of a made-up learner). `ask` recalls from memory and lists the
sources behind the answer. Memory is kept in `.memory/`, so it survives restarts.

Choices we made and why are in [docs/decisions.md](docs/decisions.md).
