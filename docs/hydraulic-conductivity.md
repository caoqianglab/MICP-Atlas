# How much does source selection change the estimate?

[Return to MICP Atlas](../README.md) · [Review procedure](screening.md) · [Calculations](analysis.md)

## Question and scope

The central question is how source eligibility shapes a summary of hydraulic conductivity in MICP-treated sand. Four selections of a fixed set of reviewed records separate this influence from changes in extraction, unit conversion or measurement review.

The search used three concepts, MICP, hydraulic conductivity and sand, with the [documented expansions](retrieval.md). Of 20 retained publications, six supplied an open article body and fourteen supplied an abstract. The software returned 31 candidates from five publications. Each reported quantity was checked against the source, its unit and its location. In particular, a flow velocity and hydraulic conductivity can share a unit.

## Decisions at the source

The identifiers refer to this search only. Follow the DOI links to identify the papers in a new search. Values in the last column are medians of the **selected records** in units of 10⁻⁶ m/s.

| Study | Evidence examined | Decision | Accepted / retrieved | Median |
| --- | --- | --- | ---: | ---: |
| [S1](https://doi.org/10.1038/s41598-024-73986-5) | Results paragraph on initial dry density | Retain the five explicit treated-sand values. | 5 / 5 | 27.00 |
| [S7](https://doi.org/10.1371/journal.pone.0327568) | Table 2 and comparisons in the text | Retain the complete table series. Exclude the untreated comparator and four observations from other comparisons or stages. | 7 / 12 | 22.00 |
| [S6](https://doi.org/10.1371/journal.pone.0329673) | Tables 6 and 7 | The group identifiers and six coefficients agree across both tables. Count Table 6 once and preserve the six excluded locations from Table 7. | 6 / 12 | 2.90 |
| [S8](https://doi.org/10.1038/s41598-025-15531-6) | Abstract checked against Table 4 | The extracted value is the lowest listed group value. Use that endpoint for the abstract-based scenario. Compare it with the selection that admits S6 alone. | 1 / 1 | 1.20 |
| [S14](https://doi.org/10.1038/s41598-023-35893-z) | Abstract checked against the article text | The article describes the low end of the reported range without specifying a group-level endpoint. Exclude this row in every scenario. | 0 / 1 | — |

S6 was flagged for a recurring table sequence. S8 and S14 were flagged because the measurements came from abstracts. The two open articles were consulted separately. The original retrieval labels were retained to distinguish the extraction step from subsequent checking.

## Reconstructing the comparison

Convert cm/s to m/s by multiplying by 0.01. Within the broad sand specimen category, calculate a median for each study, then take the median across those study values. Keep all 12 individual exclusions in force. All values below are in units of 10⁻⁶ m/s.

| Flagged studies allowed | Ordered study medians | Records | Estimate | Relative change |
| --- | --- | ---: | ---: | ---: |
| None | 22.00, 27.00 | 12 | 24.50 | Reference |
| S6 | 2.90, 22.00, 27.00 | 18 | 22.00 | −10.20% |
| S8 | 1.20, 22.00, 27.00 | 13 | 22.00 | −10.20% |
| S6, S8 and S14 | 1.20, 2.90, 22.00, 27.00 | 19 | 12.45 | −49.18% |

The two single-source additions leave the same central study at 22.00. With both contributing sources allowed, the middle pair becomes 2.90 and 22.00. Their arithmetic mean is 12.45. The relative change is 100 × (12.45 − 24.50) / 24.50.

If each measurement receives equal weight, the median instead changes from 24.50 to 17.00, a decline of 30.61%. The choice of summary therefore matters. The study-weighted summary gives each source the same influence on the ordering, regardless of the number of values reported.

## Following the estimate back to its source

Each of the 31 candidates was matched to a source by DOI, outcome, original quantity, unit and location. These five fields distinguish a citation match from a measurement match. Table 7 of S6, for example, remains traceable even though its repeated entries are absent from the numerical summary.

The two endpoint archives reproduced the counts and estimates after restoration and independent recalculation in R. The reference and selected sets share the same row decisions. Their difference therefore quantifies the influence of changing study eligibility within this set of reported sand measurements.

[Return to the workbench guide](guide.md) · [Inspect the calculation rules](analysis.md#sensitivity-to-source-selection)
