# EU Buyers: for the portfolio and the video

**One line:** Shows a small company outside the big EU countries which public buyers in Europe really buy from abroad, and what they have open now.

**Three numbers**
1. **36% against 3.5%.** Buyers were ranked with data up to 2025 and checked on 2026. Of the tenders run by our top 20 buyers per line of business, 36.2% went abroad (range 32.4 to 39.9). For the 20 biggest buyers it was 3.5%, for a plain "highest share" list 27.1%.
2. **75% of the same buyers recognised, 29% by identical names.** 150 test pairs, scored once, 90% of the joins right. The pairs were labelled by Claude, not by a person, and came from pairs that looked alike.
3. **99 of 99.** Random contracts marked "went abroad" compared with the full official notice: all right. A 100th notice could not be read.

**The finding to share:** Half of the EU tenders won from abroad come from fewer than 1 in 100 public buyers: 649 of 85,061 since 2020.
Limits: these 649 also run 17% of all tenders. A foreign company that bids through a local branch looks local. We see who won, not who tried, so it does not show that anyone is turned away. Small tenders are often not published on TED. January 2024 is only half there.

**For Kosovo:** 9 contracts since 2020 that we can see. Five came from EU bodies or Swedish aid.

**A good story for the video:** the old code for Kosovo was also typed for "other". Most "Kosovo" winners were really from Turkey, India, China or the USA. Reading the rows found it, and a test now stops it.

**Built with:** Python, DuckDB, dbt, Dagster, Parquet, scikit-learn. 2.7 million notices, 5.1 million winner lines, 14 minutes for a full update on a laptop.

**Download:** `dist/eu-buyers.zip` (made by `python make_zip.py`), about 28 MB with the data. First start downloads DuckDB, 16 MB on Windows. Needs Python 3.11.

**Must be credited:** TED (Tenders Electronic Daily), © European Union; TED CSV, CC BY 4.0; European Central Bank; Familjen Grotesk, SIL OFL.

**Don't say:** that a listed buyer will choose you; that other buyers refuse foreigners; that it is legal advice, an EU service or the first of its kind.

**Files:** `demo.json` holds real answers of the app for three lines of business plus the measurements, misses included. `shots/` has six pages at 1600x1000.
