# Flagship 3 — Architecture

```mermaid
flowchart LR
    A[Flagship 1 Olist fact data<br/>restated basis] --> B[src/build_weekly_series.py<br/>85 weekly + 20 monthly points]
    B --> C[data/*.csv + schema.sql<br/>stubs kept separate, never modelled]
    C --> D[src/diagnose.py<br/>trend, seasonality, ADF]
    C --> E[src/backtest.py<br/>17 rolling origins, horizons 1-8]
    E --> F{Model selection<br/>by backtest only}
    F -->|plain naive 21.92%| G[src/forecast.py<br/>13 weeks + 90% intervals]
    G --> H[Category / region splits<br/>sum exactly to total]
    H --> I[src/stock_memo.py<br/>STOCK UP / HOLD flags]
    G --> J[outputs/*.json<br/>verified outputs]
    I --> J
    J --> K[app/streamlit_app.py<br/>reads verified JSON only]
    J --> L[10 check scripts<br/>1,358 checks, 0 failures]
```

Rules the diagram enforces:

- The app reads **only** verified JSON outputs (`app/data_layer.py`);
  it never recomputes a forecast.
- Model selection happens at the backtest diamond; the holdout is a
  cross-check downstream, never a second selection.
- Stub data (2016 pilot, Aug–Sep 2018 tail) is stored beside the
  series and reconciles the totals, but is never modelled.
- Every arrow into `outputs/` has a check script re-deriving it a
  second way (Phase D validation, 485 checks).

PNG render: `outputs/architecture_diagram.png`
(built by `src/build_architecture.py`).
