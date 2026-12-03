section Section1;

shared CohortResults =
let
    Source = Excel.CurrentWorkbook(){[Name = "PermitSource"]}[Content],
    Counts = Table.TransformColumnTypes(Source, {
        {"Year", Int64.Type}, {"Permit type", type text}, {"Observed", Int64.Type},
        {"By day 90", Int64.Type}, {"After day 90", Int64.Type}, {"Closed unissued", Int64.Type},
        {"Open unissued", Int64.Type}, {"Uncertain", Int64.Type}, {"Median days", type nullable number}
    }, "en-CA"),
    Known = Table.AddColumn(Counts, "Known outcomes", each [Observed] - [Uncertain], Int64.Type),
    Rate = Table.AddColumn(Known, "Known 90-day share", each if [Known outcomes] > 0
        then [By day 90] / [Known outcomes] else null, type nullable number),
    Minimum = Table.AddColumn(Rate, "Minimum share", each if [Observed] > 0
        then [By day 90] / [Observed] else null, type nullable number),
    Maximum = Table.AddColumn(Minimum, "Maximum share", each if [Observed] > 0
        then ([By day 90] + [Uncertain]) / [Observed] else null, type nullable number),
    Audit = Table.AddColumn(Maximum, "Counts agree", each if [Observed] =
        [By day 90] + [After day 90] + [Closed unissued] + [Open unissued] + [Uncertain]
        then "Yes" else "No", type text)
in
    Audit;
