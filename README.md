# EU Buyers

**Shows a small company outside the big EU countries which public buyers in Europe really buy from abroad.**

Pick what you sell and where your company is. You get a list of public buyers that gave contracts to companies in other countries, how often, for how much, against how many bidders, and which of their tenders are open now. Every line links to the official notice.

Made first for companies in Kosovo, Albania and North Macedonia. It works for any country.

## Start it

You need Python 3.11 or newer.

```
python start.py
```

The first start installs one package (16 MB on Windows, up to 38 MB elsewhere). The data is already in the folder. The page opens at http://127.0.0.1:8031.

## What it found

- **Half of the EU tenders won from abroad come from fewer than 1 in 100 buyers.** That is 649 of 85,061 public buyers since 2020. Those 649 also run 17% of all tenders, so part of it is size.
- **28% of the busiest buyers** (100 or more tenders each) did not give one tender to a company in another country: 1,031 of 3,623.
- Companies in **Kosovo** won 9 contracts on TED since 2020 that we can see.

This counts companies that bid from abroad under their own address. A foreign company that bids through a local branch looks like a home company. We see who won, not who tried, so this does not show that a buyer turns foreigners away.

## Does the list help?

Buyers were ranked with data up to 2025. Then we looked at what they did in 2026, which the ranking had not seen.

| List of 20 buyers per line of business | Tenders of 2026 that went abroad |
|---|---|
| **EU Buyers** | **36.2%** (range 32.4 to 39.9) |
| Buyers with the highest plain share abroad | 27.1% |
| Buyers in the most open country | 21.9% |
| The biggest buyers | 3.5% |

A good record does not mean your bid will win.

## Is it the same buyer?

One buyer is written in many ways. A model joins them: for EDF's purchasing office it joined 583 names. On 150 test pairs of buyers it joined 75% of the true pairs, and 90% of its joins were right. Joining only identical names finds 29%. The pairs were labelled by an AI (Claude) reading them one by one, not by a person. The test holds only pairs that looked alike; true pairs with nothing in common are not counted.

## Update the data

```
uv venv -p 3.12 .venv
uv pip install -p .venv -r requirements-pipeline.txt
.venv/Scripts/python pipeline.py
```

The first run takes several hours, because it asks TED about once a second. Later runs only fetch what is new and take about 15 minutes. If a data test fails, the app keeps the last good data. To see the steps in a browser: set `DAGSTER_HOME` to the `.dagster` folder and run `.venv/Scripts/dagster dev -m eubuyers.assets`.

## Sources

- Tender notices: [TED, Tenders Electronic Daily](https://ted.europa.eu), © European Union, reuse allowed with credit (Decision 2011/833/EU).
- Notices from 2018 to 2023: [TED CSV](https://data.europa.eu/data/datasets/ted-csv), CC BY 4.0.
- Exchange rates: European Central Bank.
- Typeface: Familjen Grotesk, SIL Open Font License.

The data was changed: names joined, amounts turned into euros, errors left out. This is not an official EU service and not legal advice.

More: [PLAN.md](PLAN.md) has decisions and results, [SKILLS.md](SKILLS.md) shows which part does what.
