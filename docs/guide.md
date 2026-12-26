# MICP Atlas | Illustrated user guide

[Overview](../README.md) · [Windows download](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Windows-x64.zip) · [Portable guide](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Guide.pdf)

## 1. From a question to an estimate

MICP Atlas traces material performance estimates to individual measurements. For each reported value, the reviewer decides what it represents. A separate choice determines whether the source contributes to the analysis.

![From a question to an estimate](figures/workflow.png)

### Open the workbench

Extract the **Windows x64** ZIP to a writable folder. Inside **MICP-Atlas**, double-click **Start MICP Atlas.cmd**. Keep the console open. The browser connects to the application on your computer. If the tab stays closed, open the address printed in the console.

### Ask one question

Enter *What hydraulic conductivity has been reported for sand after MICP treatment?* in **Research question**. Choose **Find literature**. Open **Literature** and select **Search history** to inspect the terms, index, retrieval time and counts.

> Every new project starts empty. To use a local table, choose **Import data** and follow the next page. Existing work remains available in **My projects**.

## 2. Establish the measurement

A measurement acquires its meaning from the outcome, specimen, reporting basis and source location. Record these fields before comparing studies.

### Follow the article link

Open **Literature** and choose **Review candidates**. Select **Inspect** or **Check value**. Match the reported quantity and unit to the original paragraph or table cell. Read the column heading and the comparator alongside the number.

The search retains up to 20 sources, requests up to six eligible open texts and ranks up to 12 candidates per paper. **Abstract only** identifies the passage available to the workbench in that search. Follow the article link for additional context. Choose **Record a value** to add a verified observation from another location.

### Import your own table

Choose **Import data**, then **Blank template** to obtain the column names. Use **Choose a file** for a UTF-8 CSV or TSV file. For copied cells, select **Paste a table** and **Check pasted rows**. Review the preview and choose **Import measurements**.

| Field or status | Interpretation |
| --- | --- |
| metric, value, unit | Required for every row. Put the numeric value and its reported unit in separate columns. |
| doi, title, year, locator | Identify the study and the precise table, cell or passage. |
| product, scale, basis | Specify the material, setting and measurement definition. |
| label | Use a shared label for outcomes from a verified common specimen or group. |

### Decide which values to retain

In **Measurements**, choose **Edit**. Fill in **Material or product**, **Scale or setting**, **Reporting basis** and **Source location**. Select the appropriate decision and choose **Save measurement**. Use **Reopen** to return a value to review.

> Search candidates start as **Pending**. Imported rows default to **Included**. Set the status column to **Pending** when the incoming table requires review.

## 3. Separate the source decision

Keep measurement decisions fixed while changing the set of eligible studies. The resulting comparison assigns the shift in the estimate to source selection.

### Review the reason

Open **Analysis** and choose **Flagged evidence**. Read the reason for each source and inspect the linked measurements. When a sequence recurs across tables, compare group identities and units. If the observations coincide, retain one occurrence and exclude the repeated rows.

To record a concern, select **Report concern**, describe the precise issue and choose **Save concern**. The note stays in the project and its exports. A new concern places the source on hold.

### Save a selection

Use **Select none**, **Apply selection** and **Exclude all flagged sources** to establish the reference. To admit a subset, check the chosen sources and select **Apply selection**. Read the projected totals, then choose **Confirm selection**. The decision covers every page and filter.

Leave **Also include** unchecked for comparisons using fixed measurement decisions. This preserves pending rows. Individual exclusions remain in force in every selection.

| Field or status | Interpretation |
| --- | --- |
| Included | The measurement and its source are both eligible. |
| Withheld | The measurement is accepted. Its source is on hold or excluded. |
| Pending | The measurement awaits review. |
| Excluded | The reviewer has excluded this measurement individually. |

### Interpret the analysis

Open **Study summaries** and locate **Sensitivity to source selection**. The table compares the saved selection with the unflagged set. Each affected group needs a study identity, material, scale, reporting basis and an eligible value. The outcome and standard unit define the numerical comparison.

> **Compare records** checks compatibility between two values. **Paired outcomes** uses at least three matched sample labels within one study. **Scale & impact** maps evidence across settings and reporting boundaries.

## 4. Read the change in context

In the treated-sand comparison, the two additional studies had different medians. Each moved the estimate by the same amount when added alone. Together they changed which studies occupied the middle of the distribution.

![Read the change in context](figures/sensitivity.png)

### Interpret the four selections

The reference contains two study medians, 22.00 and 27.00. S6 contributes 2.90 from six distinct groups. S8 contributes 1.20 from the lowest group reported in the abstract and verified in Table 4. S14 describes a low value without specifying a group endpoint. All figures use the units on the chart.

The two middle values after both additions are 2.90 and 22.00. Their mean is 12.45. The 49.18% shift measures sensitivity to the choice of sources for this group of sand specimens.

### Preserve the calculation

In **Number audit**, insert a registry value and choose **Check statement**. In **Project notes**, record the inclusion rationale and **Save notes**. Use **Export** and **Download ZIP** to preserve the tables, figures, review decisions and project.

> Extract the ZIP. In **My projects**, choose **Restore project** and select **project.json**. The restored copy recalculates the analysis. Choose **Exit workbench** to close the local service.

[Study references and calculations](hydraulic-conductivity.md) · [Technical setup](setup.md) · [Table specification](analysis.md)
