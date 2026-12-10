# Annex C Weekly Progress Log

| Week | What we completed | Who did what | Problems and how we solved them | Plan for next week |
| --- | --- | --- | --- | --- |
| 1 (Dec 10, 2026) | Phase 0 — verified the workspace and configured GitHub remote, and added project ignore rules. Phase 1 — configured the local environment and audited all five AgriPriceBD CSV files (8,895 rows). | Tahsin Mahmud Rifat, Nazifa Tarannum Oishy, and Amir Hossain Arafat worked on Phases 0 and 1 as a team. | The audit exposed inconsistent product spellings and units, zero retail prices, and price-order anomalies. We documented the affected values for review and preserved the source data. | Review the flagged records and agree on cleaning rules. |
| 1, follow-up | Phase 2: reproducible cleaning, 15-question EDA and six charts. | Team work; Tahsin's analysis module presents the findings. | Corrected 38 inverted bounds independently, removed four zero-retail rows and retained flagged genuine observations. Added matched seasonal comparisons, calendar-day differences and robust volatility checks. | Use the verified interpretations during the viva. |
| 1, follow-up | Phases 3–4: chronological model evaluation, saved estimator and fresh DAM comparison. | Team work; Nazifa's predictor and model-card module reports the results. | Used train-only rolling validation for selection and OOF residuals for band calibration. Following the DAM migration from market.dam.gov.bd to moa-services.com, used archived HTML-table reports, checked Bengali units and divided quintal prices by 100. Evaluated coverage on 13 fresh dates. | Explain observed coverage and single-market limitations. |
| 1, follow-up | Phases 5–9: Django schema, idempotent loader, accounts, roles, single and batch inference, private history, data story and model card. | Tahsin: data story and analysis. Nazifa: predictor and model card. Tahsin, Nazifa and Amir share setup and audit credit. | Protected user-specific results, isolated invalid CSV rows, scoped downloads by user and batch UUID, and added a UTF-8 BOM for Excel. Kept seasonal queries historical by default. | Demonstrate the General User and Market Analyst journeys. |
| 1, follow-up | Phase 10 Part A: integration tests, grading quickstart, deployment dependency list and static collection verification. | Shared project milestone; individual testing assignments are unrecorded. | Exercised the real 65-row upload, audit download and SQLite loader in an isolated test database. Confirmed that all nine PNGs and all collected CSS match their source files. | Use the README and Annex C log for the grading walkthrough. |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |
| 8 | | | | |
| 9 | | | | |
| 10 | | | | |

Phases 0–10 Part A were recorded by the December 10 checkpoint. Weeks 2–10 remain open because separate weekly dates and assignments have not been documented.
