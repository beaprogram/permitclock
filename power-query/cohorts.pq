// Create a Text parameter ReportFolder with the absolute path to the reports directory.
let
    Separator = if Text.Contains(ReportFolder, "\\") then "\\" else "/",
    Folder = if Text.EndsWith(ReportFolder, Separator) then ReportFolder else ReportFolder & Separator,
    Source = Csv.Document(File.Contents(Folder & "cohorts.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(Headers, {
        {"cohort_year", Int64.Type}, {"permit_type", type text}, {"observed", Int64.Type},
        {"within_90", Int64.Type}, {"after_90", Int64.Type}, {"closed_without_issue", Int64.Type},
        {"open_without_issue", Int64.Type}, {"unknown", Int64.Type},
        {"known_issued_by_90_pct", type number}, {"observed_min_pct", type number},
        {"observed_max_pct", type number}, {"median_issued_days", type nullable number}
    }, "en-US"),
    Denominator = Table.AddColumn(Types, "known_outcomes", each [observed] - [unknown], Int64.Type),
    Audit = Table.AddColumn(Denominator, "counts_reconcile", each [observed] =
        [within_90] + [after_90] + [closed_without_issue] + [open_without_issue] + [unknown], type logical)
in
    Audit
