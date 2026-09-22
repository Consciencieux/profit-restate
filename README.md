# profit-restate

Minimum prototype: restate SCI/ChiNext profits for non-recurring government grants and R&D capitalization, export a one-page review workpaper with footnote page cites.

Proposal repo: https://github.com/Consciencieux/gonghang-cup  
First case: XGIMI (688696) 2023 annual report.

## Hard rules

- Totals ($P$, $R$, $E$): prefer structured tabular disclosure direct-read (prototype uses Eastmoney income API as a stand-in for XBRL instance files), else deterministic statement parse — **never through the model**.
- Agent only handles footnote-layer fields: project-level grants, amortization $A$, policy text, inquiry letters, page binding.
- Page numbers only from tool returns; checker is a code gate (no amount fudging).
- Two grant measures (P&L grant total vs non-recurring $S_{\mathrm{nr}}$) are listed side by side, never forced equal.

## Setup (uv)

```bash
cd /Users/zhouyi/Documents/Dev/profit-restate
uv sync --python 3.12 --extra dev
cp .env.example .env   # fill OPENAI_API_KEY / OPENAI_BASE_URL / MODEL
```

## Usage

```bash
uv run profit-restate run 688696 2023
uv run profit-restate show 688696 2023
uv run pytest -q tests/verify_688696.py
```

Outputs: `out/688696_2023_workpaper.md` (+ `.json`). PDFs cache under `data/cache/`.

## Layout

```
profit_restate/
  cli.py
  sources/     # fetch / pdf / xbrl.py (tabular or statement direct-read)
  tools/       # locate / table (agent-callable)
  agent/       # tool-calling loop
  checker.py
  restate.py
  workpaper.py
tests/
```
