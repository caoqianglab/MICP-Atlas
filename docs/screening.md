# Source screening in 2.1.1

## When to use the table

Use **Flagged evidence** under Analysis after a search, an import or a change to earlier evidence. The analysis views show the saved decisions and the reasons in **Source decisions and reasons**. Each flag links the reviewer to a specific feature of the record that merits inspection.

1. Inspect the original link and the record identifiers in each reason. Switch **Show sources** to **All sources** to review unflagged papers. **Report concern** adds a local note of up to 1,000 characters. The concern stays in the project and its exports. A changed concern puts the source on hold.
2. Check the sources to keep. **Select matches** adds all matching flagged sources, including other pages. **Select none** clears all pages and filters. **Undo changes** returns to the last saved selection.
3. Choose **Apply selection** and check the totals. The selection applies to every flagged source. All unchecked flags become Excluded. Choose **Cancel** to return without changing the saved analysis.
4. Only measurements marked Included can enter the analysis. To accept pending values as part of this step, explicitly confirm that you have checked them. The option covers all pending records in the selected sources. For finer control, leave the option off and decide measurements separately. A source with zero accepted values contributes nothing.
5. Review the updated tables, charts, record comparison and **Number audit**. Inspect **Review & history** for a record of the change. Saving a new selection invalidates previous approvals. Export the project to preserve your decisions and the original row statuses.

| Saved decision | Effect on rows marked Included |
| --- | --- |
| No flags | Eligible |
| On hold | Withheld until a source decision is saved |
| Included | Eligible, subject to individual review |
| Excluded | Withheld regardless of the row decision |

## What prompts review

- An explicit retraction flag, a supported publication notice type or a notice-like title. Confirm the status and the article version with the publisher. Possible notices found during retrieval are retained as citations. Their text does not generate automatic measurements.
- Evidence limited to an abstract or to citation metadata, or a qualifier that makes a number approximate or bounded.
- A pressure-unit conflict, an unexpected measurement dimension, a nominally nonnegative quantity below zero or a fraction exceeding 100 percent. Check whether a result is actually a change or uses another denominator.
- Inconsistent citation fields, duplicate identifiers or repeated values at the same recorded sample and location. Repeated measurements can be legitimate.
- A user-reported concern. Removing a manual note leaves independent flags in place.

## Checking quantities against the original report

An abstract flag refers to the passage that supplied a measurement. Even when open text is available, a particular measurement may come from the abstract. Inspect the listed record IDs. A notice about one record puts the whole source on hold. Its other records may still be suitable for analysis.

The qualifier check compares the reported number and its original unit. It recognizes equivalent decimal and scientific notation, including superscript exponents. A qualifier on another outcome does not apply to every number in a passage. A central estimate can appear alongside an uncertainty term. Check the original uncertainty before drawing conclusions. Qualifiers outside the retained excerpt, unusual notation and ambiguous repetitions can escape detection.

Hydraulic conductivity is a length per time. Check the original unit, baseline and scope. A velocity or an apparent exponent copied in place of a full number warrants inspection even if it has an expected unit. Check unfamiliar units against the quantity definition.

Within one source, the table check compares measurements in body row and column order for each outcome and standard unit. When the same sequence containing at least three distinct numerical values appears under different table labels, the report flags possible repeated reporting. Review both tables against their sample identities. Reordered values, rounded results and small subsets may be missed. A matching sequence could also be a coincidence. The program preserves every cell. If tables describe the same observations, exclude the duplicate rows individually before allowing that source into the analysis.

Grouping uses the project source ID, a DOI, or title and year where available. Isolated rows with no usable citation can be reported individually. Revising evidence or combining source records can reopen a decision. A prior exclusion is never silently converted to approval. An unmatched entry in the MICP reference index alone does not trigger withholding.

Screening uses the publication metadata retrieved with the search and the current project records. For current publication status, consult the linked record and any editorial notices.

## Portability

The exported report lists flagged sources. The file **tables/paper-screening.csv** lists every source and its reasons, decision and record counts. The all-records table retains the original row decision and a separate analysis status. A filtered CSV is an inspection extract. On reimport, previously withheld Included values return as Pending. Use **project.json** to restore the decisions, notes, links and review context together.

Existing 2.0.0, 2.0.1 and 2.1.0 projects open with the new screening rules. Some previously included measurements may initially be withheld. The historic data stay available. Review the flags before comparing old and new results. Save and exit earlier sessions before starting this release.
