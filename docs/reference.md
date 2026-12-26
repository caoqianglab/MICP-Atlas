# MICP checks

Every new project starts empty. A local index stores SHA-256 fingerprints of source DOI, outcome, standard unit and value from previous extractions. It checks measurements that the researcher imports or retrieves. The active project supplies all observations for analysis.

The matcher normalizes DOI and recognized outcome aliases, preserves case-sensitive unit symbols and compares values rounded to twelve significant digits after unit conversion. The same numerical value can recur in different materials or specimens. Always check the source location, material and denominator.

| Display | Interpretation |
| --- | --- |
| Aligned | The source, metric, standardized unit and value were found together. |
| Partial | The source is recognized but the outcome is outside the local coverage. |
| Check | Inspect a unit, numerical discrepancy or reporting dimension. The reference subset can omit valid results. |
| Unmatched | No matching DOI was available, including records with no DOI. |
| Unavailable | The local index could not be loaded or its integrity check failed. |

A record can have additional notes about missing locators, materials, scale or functional boundaries. Abstract-only observations retain an explicit provenance flag. The user decides which measurements to include. Inclusion decisions and estimates depend on the project records and saved choices.

MICP terms can expand to several names used for carbonate and calcite precipitation. Automatic extraction targets reported outcomes such as strength, permeability, carbonate content and selected economic and environmental indicators. The general tools are available for other topics. Search vocabulary, unit recognition and reference coverage vary across subjects.
