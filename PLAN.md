# EU Buyers: plan, decisions, results

**Niche:** small companies outside the big EU countries. **First user:** Kosovo, Albania, North Macedonia.
**Goal:** know which public buyers really give contracts to companies abroad, before spending days on a bid.
**Before/after:** tenders in 2026 that went abroad, for the 20 buyers per trade each list puts first: 3.5% for the biggest buyers, 27.1% for the plain share abroad, **36.2%** for our list.

## Steps
1. Fetch: TED CSV 2018-2023 (old format), TED search API since October 2023 (eForms), full XML notices for multi-lot notices, open tenders, ECB rates, product codes. Raw copies are never changed.
2. Clean both formats into the same tables, one file per day or year. Only days with a new raw file are cleaned again.
3. Match the different spellings of buyers and winners.
4. dbt: model, turn amounts into euros, test. A failed test stops publication.
5. Publish small files for the app.
6. App, tests, zip.

## Decisions
| Decision | Why |
|---|---|
| CSV for 2018-2023, API after that | The CSV is the official bulk file and ends in 2023. The new format is in the API. |
| No TED XML packages | `robots.txt` on ted.europa.eu disallows `/packages/`. I sent three header requests there before reading it, then stopped. Nothing was downloaded from it. |
| Full XML only for notices where the flat list cannot say who won what | One request per notice, so only where needed: 16,455 notices. |
| Count tenders, not notices or contract lines | One notice can hold 100 lots. Counting lines would let one buyer dominate. |
| Abroad = winner's address in another country than the buyer | The only thing the notices show. Branches look local: said in the app. |
| Ranking pulls short records towards the average (as if 3 more average tenders were known) | 2 of 2 is luck, 40 of 50 is a habit. The 3 was picked on 2025, tested on 2026. |
| Company number is the answer for training, hidden from the model | Gives thousands of training pairs without hand labels. |
| Same name and same town joins, even with different numbers | Buyers often type a wrong number. Raised the share found on practice pairs, cost a little precision. |
| dbt 1.12 instead of 1.7 | 1.7 silently ignored the `data_tests` section, so tests did not run. |
| Winner names that may be a private person are left out | No personal data about private people. A name is shown only when something marks a company. 3,919 names left out, some of them firms. |
| Dagster for the daily view, plain `pipeline.py` for one command | Same functions behind both. |

## Sources
| Source | Licence or terms | Size |
|---|---|---|
| TED CSV 2018-2023, data.europa.eu | CC BY 4.0 | about 560 MB zipped |
| TED search API and notices | reuse allowed with credit, Decision 2011/833/EU | 1,054,947 notices |
| ECB exchange rates | free with credit | 222,833 rates |
| Familjen Grotesk | SIL OFL | in `app/fonts` |

## Results (25 December 2026)
- **Data:** 2,708,253 award notices since 2018, 5,090,210 winner lines, 37,380 open tenders. The app counts 1,914,378 tenders since 2020 where the winner's country is known.
- **Complete:** 98-105% of TED's own monthly totals in most of late 2023 (87% in December 2023), **51% in January 2024**, 92% in February, 99-100% since March 2024. January 2024 is the switch of formats; neither source has the rest.
- **Checked against the source:** 100 random "went abroad" tenders against the full official notice: 99 right, 1 notice could not be read. 1,152 of 1,152 winner and country pairs from the flat list agree with the full notice; 48 more had no winner name to compare.
- **Matching, test scored once, settings fixed before:**

| | joins that are right | true pairs found | F1 |
|---|---|---|---|
| Buyers, same spelling | 100% | 29% | 0.45 |
| Buyers, same spelling or number | 93% | 47% | 0.63 |
| **Buyers, ours** | **90%** (82-97) | **75%** (63-86) | **0.82** (0.73-0.89) |
| Winners, same spelling | 80% | 35% | 0.49 |
| Winners, same spelling or number | 73% | 44% | 0.55 |
| **Winners, ours** | **90%** (82-96) | **64%** (50-79) | **0.75** (0.63-0.85) |

  600 pairs, 150 for practice and 150 for the test on each side. Labelled by Claude reading the names and towns without seeing scores, not by a person. Pairs come from the list of likely candidates, weighted back to its size; true pairs that were never candidates are not counted, so the real share found is lower.
- **Backtest:** 882 buyers with tenders in 2026: ours 36.2% abroad (32.4-39.9), plain share 27.1% (22.5-32.0), most open country 21.9%, any buyer in the trade 5.6%, biggest 3.5%.
- **Finding:** 649 of 85,061 EU public buyers account for half of all tenders that went abroad since 2020. They run 17% of all tenders. 1,031 of the 3,623 buyers with 100 or more tenders never visibly did. Split names inflate "never": the test found 75% of true pairs.
- **Kosovo:** 9 contracts since 2020, five of them from EU bodies or Swedish aid. Too few for any pattern.

## Bad data the checks caught
1. **Matching older than the data.** New spellings had no match yet. Two dbt tests stopped publication.
2. **A buyer called ".".** About 215 Vienna notices typed only a dot as the buyer's name and became one buyer. Left out now.
3. **False Kosovo.** The old code 1A means Kosovo, but some buyers in the UK, Estonia and Poland used it for "other": most of 32 such winners were from Turkey, India, China or the USA. Counts now only when town or name fits. Found by reading rows; a dbt test guards it.
4. **A €9,999,999,999,999 accountant** in a Dutch town. Fillers, ceilings and impossible amounts are left out of values.
5. A gap test passed while two years were missing, because a missing month had no row. Rewritten.

6. **Same data, different result.** Comparing two runs row by row showed 1,408 buyer towns and 27 small-company marks that changed by chance, where two spellings were equally common. Every tie now has a fixed rule.

## Run time (25 December 2026)
One command, `python pipeline.py`, with nothing new to fetch: **14 minutes**. Asking the sources 3.5, cleaning 0.5, matching buyers 1, winners 5, models and tests 3, publishing 0.5. A full clean of all days takes 6 minutes, the first fetch several hours.

## Known limits
- A foreign company's local branch looks local. We see who won, not who tried.
- Tenders under the EU limits (from €140,000 for goods and services of central government, €5,404,000 for works, 2026-2027) are often not on TED.
- Company size is often not stated.
- Austrian ministries become one buyer, because the notices name the Republic.
- Legal access: Kosovo from Article 79(2) of its association agreement and North Macedonia from the WTO agreement, read at the source. For Albania from the European Commission's page on the single market; the article itself was not checked. Not legal advice.

## Existing tools
| Tool | What it does | What is different here |
|---|---|---|
| OpenTender (opentender.eu) | Searches TED and national data, integrity indicators | Shows a bot check, so not tested by me. Covers more countries' national data. |
| Tender Radar (tenderradar.io) and TED tools on Apify | Tender search and award data; several Apify tools offer winner rankings and single-bid rates | From their public descriptions only, not tried. None I found ranks buyers by how often they buy abroad and tests that ranking on a later year. |
| Public Procurement Data Space | Official EU procurement data | Data for analysis, not a list for one small company. |
| ECIPE Policy Brief 05/2025 | Direct cross-border share is under 5% | A study by country, not a list of buyers. Our 3.4% fits it. |

I do not claim to be the first or only one.
