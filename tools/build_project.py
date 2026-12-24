"""Write the Power BI project (PBIP) as text files: python tools/build_project.py"""
import shutil
from pathlib import Path

import pbip
from pbip import C, S, column, field, guid, indent, measure, save, table, visual

pbip.NAMESPACE = NAME = "flexible-hours"
ROOT = Path(__file__).resolve().parents[1]
MODEL, REPORT = ROOT / f"{NAME}.SemanticModel", ROOT / f"{NAME}.Report"

# ---------------------------------------------------------------- Power Query
HALF_HOURS = '''
let
    Load = (dataset as text) as table =>
        let
            Raw = Csv.Document(
                Web.Contents("https://odre.opendatasoft.com", [
                    RelativePath = "api/explore/v2.1/catalog/datasets/" & dataset & "/exports/csv",
                    Query = [
                        select = "date_heure,nature,consommation,prevision_j1,solaire,eolien,taux_co2",
                        where = "date_heure >= """ & StartUtc & """",
                        order_by = "date_heure",
                        timezone = "Europe/Paris",
                        delimiter = ","]]),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
            Named = Table.PromoteHeaders(Raw, [PromoteAllScalars = true])
        in
            Named,
    Both = Table.Combine({Load("eco2mix-national-cons-def"), Load("eco2mix-national-tr")}),
    Kept = Table.SelectRows(Both, each List.Contains({"00", "30"}, Text.Middle([date_heure], 14, 2))),
    ToNumber = (value) => if value = null or value = "" then null else Number.FromText(value, "en-US"),
    Rows = List.Transform(Table.ToRecords(Kept), (r) => [
        date = Date.FromText(Text.Start(r[date_heure], 10), [Format = "yyyy-MM-dd", Culture = "en-US"]),
        hour = Number.FromText(Text.Middle(r[date_heure], 11, 2)),
        clock = Text.Middle(r[date_heure], 11, 5),
        nature = if Text.Contains(r[nature], "temps") then "Live" else "Verified",
        demand_mw = ToNumber(r[consommation]),
        forecast_mw = ToNumber(r[prevision_j1]),
        renewable_mw = try ToNumber(r[solaire]) + ToNumber(r[eolien]) otherwise null,
        co2_g = ToNumber(r[taux_co2])]),
    Result = Table.FromRecords(Rows, type table [date = date, hour = Int64.Type, clock = text, nature = text, demand_mw = number, forecast_mw = number, renewable_mw = number, co2_g = number])
in
    Table.Buffer(Result)
'''
DAYS = """
let
    LastDay = List.Max(HalfHours[date]),
    BestStart = (rows as table, value as function) as number =>
        let
            ByHour = List.Transform({0..23}, (h) => List.Average(List.Transform(Table.ToRecords(Table.SelectRows(rows, each [hour] = h)), value))),
            Windows = List.Transform({0..21}, (s) => ByHour{s} + ByHour{s + 1} + ByHour{s + 2})
        in
            List.PositionOf(Windows, List.Min(Windows)),
    Describe = (rows as table) as record =>
        let
            Received = List.Count(List.Select(rows[demand_mw], each _ <> null)),
            Different = List.Count(List.Distinct(rows[clock])),
            State = if Received = 48 and Different = 48 and List.NonNullCount(rows[renewable_mw]) = 48 and List.NonNullCount(rows[forecast_mw]) = 48 then "OK"
                else if rows[date]{0} = LastDay then "Day in progress"
                else if Table.RowCount(rows) > Different then "Clock change: same time twice"
                else "Values missing"
        in
            [status = State, received = Received, nature = rows[nature]{0},
             peak_mw = List.Max(rows[demand_mw]), forecast_peak_mw = List.Max(rows[forecast_mw]),
             start_real = if State = "OK" then BestStart(rows, (r) => r[demand_mw] - r[renewable_mw]) else null,
             start_naive = if State = "OK" then BestStart(rows, (r) => r[demand_mw]) else null],
    Grouped = Table.Group(HalfHours, {"date"}, {{"d", Describe, type record}}),
    Open = Table.ExpandRecordColumn(Grouped, "d", {"status", "received", "nature", "peak_mw", "forecast_peak_mw", "start_real", "start_naive"}),
    Season = Table.AddColumn(Open, "season", each if Date.Month([date]) >= 4 and Date.Month([date]) <= 9 then "April to September" else "October to March"),
    Part = (start) => if start = null then null else if start >= 10 and start <= 16 then "Afternoon" else if start <= 6 or start >= 22 then "Night" else "Other",
    Real = Table.AddColumn(Season, "best_real", each Part([start_real])),
    Naive = Table.AddColumn(Real, "best_naive", each Part([start_naive])),
    MonthSort = Table.AddColumn(Naive, "month_sort", each Date.Year([date]) * 100 + Date.Month([date])),
    MonthName = Table.AddColumn(MonthSort, "Month", each Date.ToText([date], [Format = "MMM yyyy", Culture = "en-US"])),
    Result = Table.TransformColumnTypes(MonthName, {{"date", type date}, {"status", type text}, {"received", Int64.Type}, {"nature", type text}, {"peak_mw", type number}, {"forecast_peak_mw", type number}, {"start_real", Int64.Type}, {"start_naive", Int64.Type}, {"season", type text}, {"best_real", type text}, {"best_naive", type text}, {"month_sort", Int64.Type}, {"Month", type text}})
in
    Result
"""
HOURS = """
let
    GoodDays = List.Buffer(Table.SelectRows(Days, each [status] = "OK")[date]),
    Good = Table.SelectRows(HalfHours, each List.Contains(GoodDays, [date])),
    Left = Table.AddColumn(Good, "left_mw", each [demand_mw] - [renewable_mw], type number),
    Gap = Table.AddColumn(Left, "gap_mw", each [demand_mw] - [forecast_mw], type number),
    Slot = Table.AddColumn(Gap, "slot", each
        if [hour] >= 18 and [hour] <= 20 then "Evening, 6 to 9 pm"
        else if [hour] >= 3 and [hour] <= 5 then "Night, 3 to 6 am"
        else if [hour] >= 13 and [hour] <= 15 then "Afternoon, 1 to 4 pm"
        else null, type text),
    Result = Table.SelectColumns(Slot, {"date", "hour", "nature", "slot", "demand_mw", "left_mw", "gap_mw", "co2_g"})
in
    Result
"""

# ------------------------------------------------------------------------ DAX
SUMMER, WINTER = 'Days[season] = "April to September"', 'Days[season] = "October to March"'
ALERT = "CALCULATE(PERCENTILE.INC(Days[{0}], 0.9), REMOVEFILTERS(Days), Days[status] = \"OK\")"
MEASURES = [  # name, DAX, format, description
    ("Demand", "AVERAGE(Hours[demand_mw])", "#,0", "MW, average of the selected hours."),
    ("Left to cover", "AVERAGE(Hours[left_mw])", "#,0", "MW. Demand minus wind and solar: what the other power plants must supply."),
    ("CO2 per kWh", "AVERAGE(Hours[co2_g])", "0", "g per kWh, average and not marginal."),
    ("Slot, MW left to cover", "IF(HASONEVALUE(Hours[slot]) && NOT ISBLANK(SELECTEDVALUE(Hours[slot])), [Left to cover])", "#,0", "Blank outside the three slots compared."),
    ("Slot, MW of demand", "IF(HASONEVALUE(Hours[slot]) && NOT ISBLANK(SELECTEDVALUE(Hours[slot])), [Demand])", "#,0", ""),
    ("Slot, g of CO2 per kWh", "IF(HASONEVALUE(Hours[slot]) && NOT ISBLANK(SELECTEDVALUE(Hours[slot])), [CO2 per kWh])", "0", ""),
    ("Demand, summer", f"CALCULATE([Demand], {SUMMER})", "#,0", ""),
    ("Left to cover, summer", f"CALCULATE([Left to cover], {SUMMER})", "#,0", ""),
    ("Demand, winter", f"CALCULATE([Demand], {WINTER})", "#,0", ""),
    ("Left to cover, winter", f"CALCULATE([Left to cover], {WINTER})", "#,0", ""),
    ("Complete days", 'CALCULATE(COUNTROWS(Days), KEEPFILTERS(Days[status] = "OK"))', "#,0", "Only these days are used."),
    ("Afternoon is best", 'DIVIDE(CALCULATE([Complete days], Days[best_real] = "Afternoon"), [Complete days])', "0%", "Share of days when the best 3 hours start between 10 am and 4 pm, after wind and solar."),
    ("Afternoon is best, demand only", 'DIVIDE(CALCULATE([Complete days], Days[best_naive] = "Afternoon"), [Complete days])', "0%", "Same question with total demand: the misleading view."),
    ("Afternoon is best, summer", f"CALCULATE([Afternoon is best], {SUMMER})", "0%", ""),
    ("Afternoon is best, winter", f"CALCULATE([Afternoon is best], {WINTER})", "0%", ""),
    ("Key message", '''VAR _s = [Afternoon is best, summer]
VAR _w = [Afternoon is best, winter]
RETURN "The afternoon is the best time to run machines on " & FORMAT(_s, "0%", "en-US") & " of days from April to September, and on " & FORMAT(_w, "0%", "en-US") & " in winter."''', "", ""),
    ("Gap to forecast", "AVERAGE(Hours[gap_mw])", "+#,0;-#,0;0", "MW. Real demand minus the forecast made the day before."),
    ("Gap to forecast, live data", '''CALCULATE([Gap to forecast], KEEPFILTERS(Days[nature] = "Live"))''', "+#,0;-#,0;0", ""),
    ("Gap to forecast, verified data", '''CALCULATE([Gap to forecast], KEEPFILTERS(Days[nature] = "Verified"))''', "+#,0;-#,0;0", "Includes a change of measuring method: not a forecast error."),
    ("Average error, live data", '''CALCULATE(DIVIDE(SUMX(Hours, ABS(Hours[gap_mw])), SUM(Hours[demand_mw])), Days[nature] = "Live")''', "0.0%", "Live data only, because the forecast aims at the live measure."),
    ("Alert line", ALERT.format("forecast_peak_mw"), "#,0", "The 10% of days with the highest forecast peak are above this line."),
    ("Alert days", '''VAR _line = [Alert line]
RETURN CALCULATE([Complete days], KEEPFILTERS(Days[forecast_peak_mw] >= _line))''', "#,0", ""),
    ("Justified alerts", f'''VAR _line = [Alert line]
VAR _real = {ALERT.format("peak_mw")}
RETURN CALCULATE([Complete days], KEEPFILTERS(Days[forecast_peak_mw] >= _line), KEEPFILTERS(Days[peak_mw] >= _real))''', "#,0", "Alert days that were really among the 10% highest peaks."),
    ("Share of alerts justified", "DIVIDE([Justified alerts], [Alert days])", "0%", ""),
    ("Today", '''VAR _day = CALCULATE(MAX(Days[date]), REMOVEFILTERS(Days))
VAR _peak = CALCULATE(MAX(Days[forecast_peak_mw]), REMOVEFILTERS(Days), Days[date] = _day)
VAR _line = [Alert line]
RETURN FORMAT(_day, "d mmmm yyyy", "en-US") & ": forecast peak " & FORMAT(_peak, "#,0", "en-US") & " MW. " & IF(_peak >= _line, "ALERT: avoid 6 to 9 pm.", "No alert (line: " & FORMAT(_line, "#,0", "en-US") & " MW).")''', "", ""),
    ("Days in this status", "COUNTROWS(Days)", "#,0", ""),
    ("First day", "MIN(Days[date])", "dd/mm/yyyy", ""),
    ("Last day", "MAX(Days[date])", "dd/mm/yyyy", ""),
    ("Values received", '''IF(HASONEVALUE(Days[date]) && SELECTEDVALUE(Days[status]) <> "OK", SUM(Days[received]))''', "#,0", "Blank for complete days, so that only the refused days are listed. 48 expected."),
    ("Data status", '''VAR _all = COUNTROWS(ALL(Days))
VAR _ok = CALCULATE([Complete days], REMOVEFILTERS(Days))
RETURN _all & " days read, " & _ok & " used, " & (_all - _ok) & " left out. Data up to " & FORMAT(CALCULATE(MAX(Days[date]), REMOVEFILTERS(Days), Days[status] = "OK"), "d mmmm yyyy", "en-US") & "."''', "", ""),
]
M = lambda n: field("Hours", n, True)


def build_model():
    d = MODEL / "definition"
    save(MODEL / "definition.pbism", {"$schema": S + "item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}})
    save(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600")
    save(d / "model.tmdl", """model Model
	culture: en-US
	defaultPowerBIDataSourceVersion: powerBI_V3
	sourceQueryCulture: en-US
	dataAccessOptions
		legacyRedirects
		returnErrorValuesAsNull

	annotation __PBI_TimeIntelligenceEnabled = 0

	annotation PBI_QueryOrder = ["StartUtc","HalfHours","Days","Hours"]

ref table Days
ref table Hours
""")
    save(d / "expressions.tmdl", f"""/// First moment to load, in UTC. This is midnight on 1 January 2025 in Paris.
expression StartUtc = "2024-12-31T23:00:00Z" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
	lineageTag: {guid('e1')}

	annotation PBI_ResultType = Text

expression HalfHours =
{indent(HALF_HOURS, 2)}
	lineageTag: {guid('e2')}

	annotation PBI_ResultType = Table
""")
    save(d / "relationships.tmdl", f"relationship {guid('r1')}\n\tfromColumn: Hours.date\n\ttoColumn: Days.date")
    save(d / "tables" / "Days.tmdl", table("Days", DAYS, [
        column("date", "date", False, ["isKey"]), column("status", "text"), column("received", "int", True), column("nature", "text"),
        column("peak_mw", "num"), column("forecast_peak_mw", "num"), column("start_real", "int"), column("start_naive", "int"),
        column("season", "text"), column("best_real", "text"), column("best_naive", "text"), column("month_sort", "int", True),
        column("Month", "text", False, ["sortByColumn: month_sort"])]))
    save(d / "tables" / "Hours.tmdl", table("Hours", HOURS, [
        column("date", "date", True), column("hour", "int"), column("nature", "text", True), column("slot", "text"),
        *[column(c, "num", True) for c in ("demand_mw", "left_mw", "gap_mw", "co2_g")]],
        "\n".join(measure(*m) for m in MEASURES) + "\n"))


TITLE, NOTE = (24, 4, 900, 74), "12pt"
hour = C("Hours", "hour")
PAGES = [
    ("when", "When should we run the machines?", [
        visual("title", "textbox", TITLE, text="When should we run the machines?", order=0, size="24pt"),
        visual("k1", "card", (24, 84, 296, 100), {"Values": [M("Afternoon is best, demand only")]}, "Afternoon is best: if we look at demand", order=1),
        visual("k2", "card", (336, 84, 296, 100), {"Values": [M("Afternoon is best")]}, "Afternoon is best: after wind and solar", order=2),
        visual("k3", "card", (648, 84, 296, 100), {"Values": [M("Afternoon is best, summer")]}, "April to September", order=3),
        visual("k4", "card", (960, 84, 296, 100), {"Values": [M("Afternoon is best, winter")]}, "October to March", order=4),
        visual("message", "card", (24, 194, 1232, 66), {"Values": [M("Key message")]}, "Key message", order=5, card=18),
        visual("summer", "lineChart", (24, 270, 610, 220), {"Category": [hour], "Y": [M("Demand, summer"), M("Left to cover, summer")]}, "April to September, MW by hour of the day", order=6),
        visual("winter", "lineChart", (646, 270, 610, 220), {"Category": [hour], "Y": [M("Demand, winter"), M("Left to cover, winter")]}, "October to March, MW by hour of the day", order=7),
        visual("starts", "clusteredColumnChart", (24, 500, 610, 176), {"Category": [C("Days", "best_real")], "Series": [C("Days", "season")], "Y": [M("Complete days")]}, "Best 3 hours of the day: afternoon or night? (number of days)", order=8),
        visual("slots", "tableEx", (646, 500, 610, 176), {"Values": [C("Days", "season"), C("Hours", "slot"), M("Slot, MW left to cover"), M("Slot, MW of demand"), M("Slot, g of CO2 per kWh")]}, "Three slots compared", order=9),
        visual("status", "card", (24, 680, 1232, 36), {"Values": [M("Data status")]}, order=10, card=11),
    ]),
    ("trust", "Can we trust the forecast?", [
        visual("title", "textbox", TITLE, text="Can we trust the forecast?", order=0, size="24pt"),
        visual("today", "card", (24, 84, 1232, 66), {"Values": [M("Today")]}, "Alert of the day", order=1, card=18),
        visual("k1", "card", (24, 160, 296, 100), {"Values": [M("Average error, live data")]}, "Average error, live data", order=2),
        visual("k2", "card", (336, 160, 296, 100), {"Values": [M("Alert days")]}, "Alert days", order=3),
        visual("k3", "card", (648, 160, 296, 100), {"Values": [M("Justified alerts")]}, "Really among the highest peaks", order=4),
        visual("k4", "card", (960, 160, 296, 100), {"Values": [M("Share of alerts justified")]}, "Share of alerts justified", order=5),
        visual("gap", "clusteredColumnChart", (24, 272, 1232, 240), {"Category": [C("Days", "Month")], "Y": [M("Gap to forecast, verified data"), M("Gap to forecast, live data")]}, "Real demand minus forecast, MW: the step appears when the measure changes", order=6),
        visual("note", "textbox", (24, 524, 1232, 160), text="Do not read the verified months as forecast errors. Verified figures replace live figures after some weeks, and they are higher. The forecast is made for the live measure, so its error is judged on live data only. The alert compares days with each other, so this step matters less.", order=7),
    ]),
    ("data", "Is the data safe?", [
        visual("title", "textbox", TITLE, text="Is the data safe?", order=0, size="24pt"),
        visual("rule", "textbox", (24, 78, 1232, 90), text="A day is used only if its 48 half-hours are all there, once each. The verified data gives demand every half-hour and the live data every quarter of an hour, so only half-hours are kept for both.", order=1),
        visual("statuses", "tableEx", (24, 180, 1232, 180), {"Values": [C("Days", "status"), M("Days in this status"), M("First day"), M("Last day")]}, "Days read", order=2),
        visual("refused", "tableEx", (24, 372, 1232, 200), {"Values": [C("Days", "date"), C("Days", "status"), M("Values received")]}, "Days left out", order=3),
        visual("source", "textbox", (24, 590, 1232, 100), text="Source: RTE eCO2mix, published by ODRE under the Open Licence 2.0. Click Refresh: the report reads the data online. There is no file to download.", order=4),
    ]),
]


def build_report():
    d = REPORT / "definition"
    save(REPORT / "definition.pbir", {"$schema": S + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                      "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    save(d / "version.json", {"$schema": S + "item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    save(d / "report.json", {"$schema": S + "item/report/definition/report/2.0.0/schema.json", "themeCollection": {}})
    save(d / "pages" / "pages.json", {"$schema": S + "item/report/definition/pagesMetadata/1.0.0/schema.json",
                                      "pageOrder": [p[0] for p in PAGES], "activePageName": PAGES[0][0]})
    for name, title, visuals in PAGES:
        save(d / "pages" / name / "page.json", {"$schema": S + "item/report/definition/page/2.0.0/schema.json", "name": name,
                                                "displayName": title, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for vname, v in visuals:
            save(d / "pages" / name / "visuals" / vname / "visual.json", v)


if __name__ == "__main__":
    for old in (MODEL, REPORT):
        shutil.rmtree(old, ignore_errors=True)
    build_model()
    build_report()
    for folder, kind in ((MODEL, "SemanticModel"), (REPORT, "Report")):
        save(folder / ".platform", {"$schema": S + "gitIntegration/platformProperties/2.0.0/schema.json",
                                    "metadata": {"type": kind, "displayName": NAME}, "config": {"version": "2.0", "logicalId": guid(kind)}})
    save(ROOT / f"{NAME}.pbip", {"$schema": S + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                 "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    print("project written")
