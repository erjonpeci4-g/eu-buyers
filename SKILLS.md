# Skills: where they are and what they did

| Skill | Where | Measured effect |
|---|---|---|
| Polite, resumable fetching | `eubuyers/net.py`, `eubuyers/fetch/` | 1,054,947 notices, 0 failed days, about 1 request a second |
| Merging two formats | `eubuyers/clean.py`, `eubuyers/notice_xml.py` | 1,152 of 1,152 checked winner and country pairs right |
| Incremental loads and refills | `eubuyers/clean.py`, `pipeline.py --refill` | full clean 6m11s, next run 28 seconds, 1 of 845 days cleaned |
| Surviving a failed source | `pipeline.py`, `tests/test_pipeline.py` | goes on with the last copy and says so |
| Name matching with a trained model | `eubuyers/match/build.py` | buyers: finds 75% of true pairs, identical names find 29% |
| Weak supervision | `eubuyers/match/build.py` | trained on company numbers, no hand labels used for training |
| Honest evaluation | `eubuyers/match/evaluate.py`, `data/labelled_pairs.csv` | separate practice and test pairs, test scored once, ranges reported |
| dbt models and tests | `dbt/` | 19 models, 29 data tests, 2.5 minutes; stopped publication on two real problems |
| Dagster | `eubuyers/assets.py` | 28 assets, 26 checks, daily parts; one day loaded through it as a check |
| DuckDB and Parquet | `dbt/`, `eubuyers/export.py` | 2.4 million spellings and 5 million lines on a laptop |
| Out-of-time backtest | `eubuyers/check/backtest.py` | 36.2% against 27.1% (plain share) and 3.5% (biggest) |
| Completeness against the source | `eubuyers/check/coverage.py` | showed that January 2024 is only 51% there |
| Traceability | `app/page.html`, `eubuyers/check/source.py` | every contract links to its notice; 99 of 99 readable ones right |

| Same input, same output | `dbt/models`, `eubuyers/export.py` | a comparison of two runs found 1,408 buyer towns that changed by chance; ties now have fixed rules and two rebuilds match row by row |

## Dropped, or no help
- **Text embeddings on the GPU:** not built. The simple features were enough to test first, so I cannot say if they would help.
- **Removing contradictory training pairs:** F1 0.591 against 0.578 at the same cut on practice pairs, too small to count.
- **TED XML packages:** the site's robots.txt says no.
- **GitHub Actions schedule:** not built. The lake is too big to rebuild there; run `pipeline.py` instead.
- **Dagster schedule:** defined, but only runs while Dagster is open. The whole graph was not run through Dagster, only one part; `pipeline.py` ran everything.
