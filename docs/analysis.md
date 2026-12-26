# Project analysis and verification

## Starting with your own material

Each project begins with a question or imported measurements. The active project supplies every observation for analysis. The MICP reference index highlights matches and discrepancies for review.

Choose UTF-8 for the import file. A byte order mark is optional. The reader accepts comma, tab and semicolon separators. Quote fields that contain the separator and double any embedded quotation marks. A file may contain up to 5,000,000 bytes and 100 named columns. A project may contain up to 12,000 measurements. Validation stops at the first malformed row.

Use one measurement per row and provide the three required columns `metric`, `value` and `unit`. Downloading the template supplies headings only. Column order is flexible. The legacy template is accepted. Common English and Chinese column headings are recognized. Extra cells are retained in the project's metadata and do not control the calculations. Whitespace is compacted and equivalent Unicode spellings are normalized. Invisible formatting characters in labels, materials, scales and reporting bases are rejected to prevent accidental matches.

| Column | Purpose |
| --- | --- |
| metric | Consistent name for one outcome. The analysis distinguishes case and wording. |
| value | Decimal or scientific notation. Provide a signed numeric value without thousands separators, a unit or a percent sign. Zero is allowed. Nonzero absolute values must be between 1e-40 and 1e40. |
| unit | The unit as reported, including any denominator. Enter `1` for an unspecified dimensionless number. Use `fraction` only when conversion to a percentage is appropriate. |
| label | A specimen or matched group identifier within a study. Leave blank when matching cannot be justified. |
| product | Material or product class. Keep different classes separate. |
| scale | Setting in which the result was obtained. Leave unknown settings blank. |
| basis | Measurement definition or functional unit. Include the reporting boundary, denominator, reference period and type of statistic when relevant. |
| doi | A DOI, DOI resolver URL or DOI-prefixed identifier. The application checks syntax locally. |
| title, year | Publication or dataset title and four-digit year, if known. |
| locator | Section, page, table, cell or other precise citation. |
| note | Context, limitations and handling notes. |
| id | Optional unique identifier. Start with an ASCII letter or digit and use up to 96 ASCII letters, digits, hyphens, underscores or dots. Case alone cannot distinguish identifiers. |
| status | Optional decision. Allowed values are Included, Pending and Excluded. Imported rows default to Included. |

If an import lacks identifiers, the software assigns them. If a new upload reuses an identifier from a prior batch, the project can retain a replacement ID and the original ID. Use `project.json` to restore a complete project. Reimporting an analysis CSV creates a new local batch and does not preserve source links, decisions, history or project identity in full.

## Reviewing retrieved measurements

Values extracted from public article text or abstracts enter the project as **Pending**. Verify the outcome, unit, location, comparison basis and meaning of the number before including it. An endpoint, change, range bound or control may appear in the same passage. Some publications supply only citation metadata. Missing information remains missing.

New automatically retrieved records have no specimen label until one is assigned. A document and passage label in an earlier project identifies text and cannot establish that two outcomes came from the same specimen. Assign the same verified specimen label to each measurement only after confirming the relationship. Retain the source location for traceability.

## Flagged evidence and paper decisions

Use **Report concern** to add a reason on a publication or measurement. **Flagged evidence** lists sources and the specific issues found in their records. Read the original context and consider whether each concern affects your research question. A numerical inconsistency may come from the source, transcription or extraction. An abstract can omit information needed to interpret the measurement. Use the source link to resolve each question against the original report.

The workbench applies two separate decisions. The row decision says whether you accepted a particular measurement. The source decision controls whether that source may contribute to the analysis.

| Saved source decision | Effect on analysis |
| --- | --- |
| Clear | No current concern. Only rows marked Included enter the analysis. |
| Hold | A flagged source awaits a decision. All its measurements stay out. |
| Include | You accepted this flagged source. Only rows marked Included enter the analysis. |
| Exclude | You excluded this flagged source. All its measurements stay out. |

Choose any subset of the flagged sources, or select none to exclude all of them. Check the projected count and confirm. The choices cover all pages, including sources hidden by the current filter. A separate confirmation can mark pending values from selected sources as Included after you have verified them. Leaving that option off preserves their Pending status. Rows you individually excluded stay excluded either way. Revisit the table to change a decision. Changes to the underlying evidence can require a fresh decision.

**Withheld** counts rows you accepted individually but that source screening keeps out of the current analysis. Included, Withheld, Pending and Excluded totals account for every measurement exactly once. A citation without measurements can still be flagged and reported. It contributes no values. The counts, contrasts, summaries, prediction errors and figures all use the saved selection.

## Reproducible calculations

### Units

The original value and unit are retained separately from the normalized number and standard unit. The following transformations apply to entire unit fields. Unit symbols are case sensitive. Other units remain unchanged and only match the exact same unit string. Currency, compound denominators and material classes are never inferred.

| Standard unit | Inputs and multipliers |
| --- | --- |
| MPa | MPa × 1, Pa × 1e-6, kPa × 0.001, GPa × 1,000, N/mm2 or N/mm² × 1 |
| m/s | m/s × 1, cm/s × 0.01, mm/s × 0.001 |
| mm | mm × 1, m × 1,000, cm × 10, μm, µm or um × 0.001 |
| m3 | m3 or m³ × 1, L × 0.001 |
| % | %, ％ or percent × 1, fraction × 100 |
| MJ | MJ × 1, J × 1e-6, kJ × 0.001, kWh × 3.6 |
| kg | kg × 1, g × 0.001, mg × 1e-6 |

### Evidence boundaries

The first available source key is used in the following order.

1. The normalized DOI.
2. The linked publication identifier.
3. The supplied title and year.
4. The import batch or manual entry collection.

Only the first three identify a study for counting purposes. Rows with no source key can still be summarized within their own batch. Records split further by material, scale, reporting basis, outcome and standard unit. A missing field is its own category. Matching blanks cannot establish equivalence. Look for repeated reporting or shared observations before interpreting any mean.

Only **Included** records from eligible sources contribute to group size, arithmetic mean, median, range and sample standard deviation. The standard deviation uses the number of rows minus one as its denominator. It is undefined for a single row. The unit of observation is a reviewed measurement within its study.

For compatible, distinct rows, the difference is A minus B. The relative change is 100 times the difference divided by B, defined only for a positive reference. Percentage differences use percentage points. Conversion and subtraction use the source decimal values before conversion to floating point. Summaries and fits use normalized double-precision inputs. Numbers with many significant digits may become indistinguishable during normalization. For regression the software expresses each axis in a common integer scale that represents its binary inputs exactly. It calculates centered sums of products and deleted residual ratios before rounding the results to double precision.

### Matched outcomes

Each pair series requires at least three distinct labels with one measurement per outcome and unit combination in the same source, material, scale and reporting basis. Ambiguous repeated combinations are omitted. A label with more than twelve outcome and unit combinations is omitted from fitting. Outcome names and standard units determine the alphabetical order of X and Y.

The slope and intercept minimize squared deviations in Y. Pearson's correlation is undefined when either variable is constant. Constant X also prevents estimation of a unique slope and intercept. A zero fitted slope is allowed when Y is constant and X varies.

Prediction error is the mean absolute error from leaving each matched label out once. The linear calculation uses the ordinary least squares deleted residual, dividing each residual by one minus its leverage. Linear prediction error is withheld if removing any label leaves no variation in X. A very high leverage can yield a large, well-defined prediction error. The baseline predicts the mean Y of the other labels. The intercept uses the Y unit and the slope measures change in Y per unit change in X. For a percentage outcome, the intercept is a percentage and differences and prediction errors use percentage points (pp). These tests describe the matched observations within their own context. For extrapolation, evaluate a separate set of observations at the target site or scale.

### Number audit

Insert statistics from the current registry using the workbench controls. A placeholder such as `{{stat:included}}` resolves against the active evidence. The audit flags unsupported numeric literals, malformed or joined placeholders, mismatched display values and unknown keys. Avoid appending another unit or percent sign directly to a placeholder. Use the units supplied by the registry. The audit traces the registered values. The reviewer interprets the surrounding scientific statement.

The registry lists summary statistics for the first 500 groups and 500 paired series. All groups and series remain available in the analysis tables. Group and series keys follow the current record order. Recheck them after changes. The evidence digest identifies the ordered rows, publication records and screening results. The registry includes counts of withheld measurements (`{{stat:withheld}}`), flagged sources (`{{stat:flagged_sources}}`) and flagged sources contributing at least one measurement (`{{stat:flagged_used}}`). Review history uses its own project version check.

## Export and independent verification

The ZIP contains `project.json` for project restoration, `analysis.json`, `report.md`, `notes.txt`, `checks.csv` and the tabular archive. The report lists each flagged source with reasons, the saved choice and its impact on the counts. The complete source table in `tables/paper-screening.csv` includes sources without measurements. The `key` column links to `paper_key` in the row tables. `tables/evidence.csv` contains only values that contributed to the analysis. `tables/all-records.csv` contains every observation. Compare `status` (the row decision) with `analysis_status` (the effective result after source screening). A flat CSV does not carry complete screening history. If you reimport these row tables, previously withheld observations return as Pending. Restore `project.json` to retain the reasons and source choices. `tables/members.csv` and `tables/points.csv` connect groups and paired estimates to individual IDs.

All CSVs use UTF-8. Formula-like text receives a leading apostrophe for spreadsheet use. Text that already has apostrophes before a formula prefix receives one more to preserve distinct labels. The original text remains in the project JSON. Signed numeric values remain numeric. SVG figures appear only when there are included observations. The coverage chart displays up to twenty outcome labels, ordered by count. The report links to a separate SVG scatter chart for each of the first twenty eligible paired series. Each point has a title with the matched label, record IDs and normalized values. All points for every series are exported to the tables.

Inspect the archive before sharing. It may contain excerpts, import metadata, annotations, original values, reviewer names and decision notes. Restoring an exported project creates a new workspace copy. Earlier events and decisions are stored separately in the restored project's history and review_history fields. Exports of restored projects include these histories in tables/earlier-events.csv and tables/earlier-reviews.csv when present. Renew any required review in the new copy.

Run the following from the extracted Windows application directory, replacing the quoted path with an exported ZIP.

```powershell
.\runtime\python.exe -B -X utf8 workflow\verify.py "path\to\project.zip"
```

The verifier reads without extracting, checks every member against `manifest.json`, validates project structure and recalculates the archived results with the current installation. Use the same program version, reference index and Python runtime for byte-level comparison. The archive check establishes internal consistency. For a historical 2.0.1 archive it reproduces the earlier file format and reports the absence of source screening. If you restore that project in this release, screen the flagged sources before comparing new results with the earlier export. A checksum cannot authenticate the origin of a file. The verification tool limits total uncompressed size to 512 MB.

To additionally check numeric output, install base R and make `Rscript` available on PATH. The following optional command runs the Python checks followed by R.

```powershell
.\runtime\python.exe -B -X utf8 workflow\verify.py "path\to\project.zip" --r
```

For current archives, the R script derives the eligible measurements from the paper table and row decisions, checks each paper's totals and compares the resulting row list to the evidence table. It independently checks conversions on all rows and verifies summary statistics, memberships, paired labels, units, context and linear estimates against the supplied group and pairing assignments. No remote literature service is called during verification.

## Sensitivity to source selection

In Study summaries, compare two sets of reviewed measurements. The first excludes every flagged source. The second follows the saved source decisions. Both respect individual exclusions. A pending or held measurement cannot enter either estimate. Keep the same measurement decisions and context across scenarios to isolate the influence of source selection.

For each affected outcome, standardized unit, material, scale and reporting basis, take the median within each identified study and then the median across studies. Each study contributes one number. Records without a study identifier or complete context cannot support this comparison. Check whether the studies and samples are comparable before interpreting the result. Check specimen identities for overlapping observations.

The absolute difference is the saved estimate minus the unflagged estimate. For percent outcomes this difference is in percentage points. The relative change divides that difference by the unflagged estimate and multiplies by 100. It requires a positive reference. Dashes indicate unavailable quantities. The contrast measures the descriptive sensitivity of the estimate to source selection.

Version 2.1.1 includes `tables/sensitivity.csv` and a report section for eligible comparisons. The optional R check reconstructs the study medians and compares them with the exported results. Earlier archives retain their original format.
