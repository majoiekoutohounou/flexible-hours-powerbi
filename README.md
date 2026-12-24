# When should the factory run its machines?

**A Power BI case study in business analysis.** Real public data on French electricity, January 2025 to 23 December 2026, read online by the report. The factory and its costs are fictional.

![Report page: the afternoon is the best time on 74% of days from April to September, and on 38% in winter](docs/report.jpg)

## The question

A factory manager says: *"Electricity is under less pressure at night. So we should run our heaviest machines at night, all year?"*

## The answer: not in summer

| Best 3 hours of the day are in the afternoon | Share of days |
|---|---|
| If we only look at demand | 1% |
| After wind and solar, all year | 56% |
| After wind and solar, **April to September** | **74%** |
| After wind and solar, October to March | 38% |

Demand is almost always lowest at night: the manager is right on that. But in the afternoon, solar power covers a large part of demand. What matters is **what the other power plants must still supply**: demand minus wind and solar.

**The one slot to avoid all year is the evening, 6 to 9 pm.** In summer it leaves 37,064 MW to cover, against 30,254 MW from 1 to 4 pm.

## The recommendation

- **April to September:** run the flexible machines from 1 to 4 pm. No night shift needed.
- **October to March:** the afternoon and the night are close (44,667 and 42,392 MW). The night only wins if the saving is higher than the cost of night work. **Check the noise first:** if people live nearby, night work may need soundproofing, or may not be possible.
- **All year:** nothing flexible from 6 to 9 pm.

This fits the reform of off-peak hours under way in France until 2027, which moves some off-peak hours to between 11 am and 5 pm.

**What it could be worth, with invented figures:** 2 MW moved for 3 hours, 230 days a year, is 1,380 MWh. With a price gap of €40 per MWh, that is about €55,000 a year. The factory must replace both figures with those of its own contract.

## The trap: a forecast that looks wrong

Every month up to October 2026, real demand is above the forecast, by 1,075 MW on average in November 2025 for example. In November 2026 the gap is suddenly -167 MW.

The forecast did not improve overnight. **The measure changed.** Recent figures are live estimates; they are later replaced by verified figures, which are higher. So the report judges the forecast on live data only: **1.5% average error**.

## The alert of the day

Each refresh compares today's forecast peak with the 10% highest days. Tested on 719 days: 72 alerts, of which **60 were justified (83%)**. The line is calculated on the same days, so expect a little less in real use.

## The report refuses bad days

A day is used only if its 48 half-hours are all there, once each. Of 723 days, 719 are used. Left out: the two spring clock changes, where the source gives the same time twice, one day with a missing value, and the day in progress.

## Open it

1. Download this repository and open `flexible-hours.pbip` with Power BI Desktop.
2. Click **Refresh**. If asked, choose **Anonymous** access and the **Public** privacy level: the data is open.

There is no file to download. The figures will move as new days arrive. On 24 December 2026 they matched a separate calculation in Python: [`results/`](results/expected_figures_2026-12-24.json), written by `tools/expected_figures.py`.

## Limits

- **There are no prices in this data.** Less pressure on the grid often means lower prices, but only the factory's contract tells what it saves.
- **CO2 is not the main argument.** The gap is real (9 g per kWh in the summer afternoon, 15 in the evening) but small, because French electricity is already low in carbon. These are averages.
- Live data is kept for a few weeks only: the 1.5% error covers November and December 2026.
- The report must be refreshed by someone. A daily refresh and an e-mail alert need the online Power BI service.

Data: RTE, éCO2mix, published by [ODRÉ](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/) under the [Open Licence 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/).
