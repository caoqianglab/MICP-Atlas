# Finding publications from one question

Start with the material or subject and the outcome you want to investigate. A single question is sufficient. Leave out confidential details. Imports stay on your computer. A search sends terms derived from your question to public indexes and sends eligible article identifiers to public archives. No account or API key is needed. The search does require an internet connection.

## How questions are interpreted

The workbench recognizes MICP and expanded forms of its name. It adds these equivalents only when the question identifies that topic. Other research questions use their own terms. English keywords and a limited set of Chinese phrases are supported. The phrase list translates common materials and outcomes. Check the displayed search terms and refine the wording if an important concept is missing. English field-specific terms usually work best outside the mapped vocabulary.

The parser removes common question words and uses up to six concept groups. It joins synonyms within a group with OR and different groups with AND. Priority goes to recognized phrases, then remaining keywords. Search history retains the question, terms, actual index query, UTC time and counts. Apply date restrictions and eligibility criteria during screening.

## Retrieval and limits

1. [Europe PMC](https://europepmc.org/RestfulWebService) supplies matching citations and available public abstracts. The search uses titles and abstracts. It requests up to 35 hits, screens the available fields, ranks matches using term overlap, title matches and text availability, and keeps up to 20 unique sources. Deduplication uses DOI, PMID, PMCID and normalized title with year. MICP searches include an extra check for materials and mineralization context.
2. When Europe PMC fails or supplies no eligible sources, the workbench tries the [Crossref works API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/). This fallback searches bibliographic fields and keeps matching journal articles. It uses deposited abstracts where available. A broad Crossref hit count can greatly exceed the number matching the screening rules. The workbench records which index supplied the displayed results.
3. For up to six highly ranked Europe PMC records marked open access and carrying a PMCID, the workbench checks the [PMC Open Access Subset](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/). It requests the highest listed public version, checks its open status and identifiers, and reads machine-readable article XML. If that service is unavailable, the workbench can try [Europe PMC open XML](https://europepmc.org/downloads/openaccess). It verifies identifiers before using the article body. No subscription credentials or publisher login are used.
4. Article retrieval is bounded by time, size and concurrency limits. If an article cannot be read reliably, the record falls back to its public abstract or citation. A network failure across both indexes produces an error. A completed search with no retained sources explicitly reports that outcome.

The search provides a ranked starting set. Coverage follows the public indexes and the availability of machine-readable text. Repeated searches can change as indexes, identifiers and versions are revised. Save the current project and export the evidence if you need a record of what was retrieved.

## What the labels mean

| Access | Information the workbench retrieved |
| --- | --- |
| Open full text | A verified, openly accessible article body was available. An individual candidate may still cite an abstract when that was the passage used. |
| Abstract only | The public abstract was available. This can include subscription articles, open articles outside the retrieval limit, or articles whose XML could not be verified. |
| Metadata only | The index supplied a citation without usable text. No values were inferred. |

A label describes the evidence used in this run. Follow the source link to check the original and its reuse terms. Only short passages and structured candidates are retained. Check rights before sharing excerpts or redistributing a project.

## How to review a candidate

The workbench scans selected outcome sections, simple tables with explicit units, and public abstracts. It recognizes a limited set of end points such as strength, permeability, carbonate content, porosity, cost, energy use, carbon footprint, accuracy and energy density. Other topics can still yield citations. Figures, image-only PDFs, supplementary files, complex tables and unlabelled numbers require manual extraction. The workbench never estimates missing values.

Each candidate requires a supported outcome and an explicit unit. The scanner keeps up to twelve candidates per source, giving priority to simple tables and requested outcomes. A warning appears when an additional distinct ranked value exceeds this cap. The list is selective even without that warning. Searches for hydraulic conductivity alone and searches for carbonate content together with UCS or compressive strength limit the list to the requested outcomes. The scanner tries to exclude thresholds, ranges, uncertainty terms and results attributed to earlier work. Cross-check the outcome label and inspect the original table for additional measurements. A reported uncertainty stays in the excerpt when available. The candidate value retains the central estimate.

**Hydraulic conductivity.** The Conductivity outcome uses m/s, cm/s or mm/s. A reciprocal-second symbol in the source becomes a slash in the unit field. Superscript powers of ten may appear as scientific notation in the value field. Compare the number, exponent and unit against the original passage. The software tries to distinguish hydraulic conductivity from a flow velocity in the same units. Confirm whether a candidate describes an untreated baseline, a final measurement or a change. A note identifies cases where the outcome depends on a preceding sentence or the meaning of *k* in a section on permeability. These cues require review.

**Tables.** A unit may appear in a column heading, a row heading or the cell itself. A two-row header is supported when a single group spans the measurement columns, the first column spans both header rows, each subcolumn has its own label and the body rows name the outcome and unit. Check complex tables, scaled headings and log-transformed values separately. For a peak stress column, the scanner requires a caption that identifies UCS without a competing stress type. The note identifies this use of the caption. Table rows count from the first body row. Equal values in separate table cells keep their own locations. Repeated prose mentions can collapse to one candidate per metric, value and unit. Check whether two tables reuse the same series before treating those cells as independent observations.

**Ordered outcomes.** When two values are linked to two distinct measures by “respectively”, the scanner checks that their units match the named measures. A control statement may refer to two outcomes from the immediately preceding sentence in the same paragraph. The units must match in the same order. The note flags this extra context. Review both sentences before deciding. Sentence and paragraph numbers refer to the parsed text.

**Pressure units.** A warning and a **[Pressure unit conflict]** note flag an identical number for the same pressure outcome in different units within a source. The check includes candidates below the display limit. Numbers and units stay as reported. Different measurements can coincide by chance and discrepancies involving rounded numbers may escape this check. Compare the original table, text and abstract before deciding which value to use.

Every extracted measurement starts as **Pending**. Verify the source location, metric, original quantity and unit. Fill in the material, measurement setting, sample label and reporting basis only where supported by the study. Correct or exclude uncertain candidates. Mark a measurement **Included** only after review. Use the same sample label across outcomes only when the study confirms that they refer to the same specimen. Check whether several observations share specimens.
