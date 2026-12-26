# Projects and local storage

## Starting with your own evidence

A fresh workspace is empty. There are no observations, retrieved publications, approvals or automatically created projects. Opening the application does not start a literature search. Returning to a workspace opens the last selected project if one was selected before exit.

Enter one research question to search for literature. Alternatively, import a table, create a blank project or restore a previous export. A new project keeps existing projects intact. Switching the active project also changes it for other tabs connected to the same local session. Refresh a stale tab before changing any records.

## Search and review

A search sends terms derived from the submitted question to public literature indexes. Retrieval of eligible open articles uses public article identifiers. The workbench does not send imported tables, private notes, reviewer details or project history to those services. Avoid putting private information into search terms. Opening a source link in your browser contacts that site directly.

Search results include their access category and citation details. New measurements from searches begin as **Pending**. Inspect each value, unit, material, source location and reporting basis before including it. Excluded and pending measurements are preserved for review. Quantitative analysis uses **Included** measurements only when their source is eligible. An abstract may lack context needed to support a comparison. A missing value says nothing about the measured outcome.

A search can add to the current project. The workbench checks publication identifiers and citation metadata for duplicates. When the source, location, sample label, metric and unit all match, equivalent decimal and scientific representations count as the same reported value. The first reported form and any subsequent review remain available. Different units or locations remain separate for inspection. Check related papers and repeated reports for overlapping observations.

When records share a title and year, conflicting identifiers keep them separate. A later search can supply a missing citation field such as a DOI. Existing measurement edits and earlier extractions are retained. Search-specific warnings are preserved in the project JSON alongside the corresponding query.

While a search runs, let it finish or cancel it before editing the project. Cancellation discards results still in transit. A request that already reached a public index cannot be withdrawn. A failed or interrupted search keeps previous evidence. Reopening a project never silently restarts a search.

## Screening a source

Use **Report concern** to record a reason for checking a publication or measurement. The note stays in the local project, history and export. This action sends nothing to the author, publisher or any external service. A screening flag identifies a question to resolve. It does not establish an error or misconduct.

In **Flagged evidence**, inspect the source, reasons and associated measurements. A newly flagged source starts on hold. Check the sources you want to use. **Apply selection** covers all pages and filters. The confirmation shows the effect on your analysis. To omit every flagged source, choose **Select none**, apply and confirm. Unflagged sources remain eligible. Choices only affect the active project.

| Saved state | Effect on measurements |
| --- | --- |
| No flags | Values marked Included can contribute. |
| On hold | All values from this source are withheld pending a decision. |
| Included | Reviewed values marked Included can contribute. |
| Excluded | No values from this source contribute. Individual decisions stay on file. |

To accept pending measurements from the selected sources, check them against their originals and tick the separate confirmation box. Pending values otherwise keep their status. Individually excluded values remain excluded. Restoring an exported project recalculates signals and retains matching source decisions. Independent reviewer approval requires a fresh review.

Editing a reported concern places its source back on hold. Removing the only manual concern clears the flag if automatic checks find no other issue. Changes to a paper's values, units, citation identity or detected concerns can reopen screening. A source with a prior decision can require confirmation even after an automatic signal disappears. When records move between citations, their reported concerns follow them. Verify the grouping before applying a selection.

Before proposing a formal review, include at least one eligible value. Resolve sources on hold that have any pending or included measurements, and review pending values from eligible sources. Pending values on explicitly excluded sources remain outside the analysis. Saving new choices invalidates earlier independent approvals.

## Files and recovery

The Windows launcher uses the writable folder beside the application. Project data are stored in `local/projects-v2/atlas.sqlite3`. This file includes saved project versions, imported table content, project notes, authorship declarations and decisions. Each successful mutation commits the project and active selection together. A failed transaction leaves the previous version available. The service rejects writes from older tabs. The database keeps one prior snapshot per project for recovery.

The workspace preserves raw text received from the importer and the SHA-256 identifier of each batch. A conflicting row ID in an appended batch receives a new project ID. The supplied ID is retained in the record. The first version of an edited record remains attached to it. A duplicate upload of the same bytes to the same project is rejected.

To back up all projects, exit the workbench and copy the entire `local/projects-v2` directory. Keep the folder private. For a portable copy of a single project, export its ZIP. A workspace save creates a new archive under `local/exports`. Browser downloads follow the browser's download settings. Keep original upload files separately. Project exports contain structured rows, additional columns and import provenance. They do not include the private database or raw uploaded files.

To restore, extract the ZIP and select its `project.json` file. This creates a new project, recalculates the analysis and keeps past events as an imported history. Prior approvals do not transfer. Review restored files before trusting or sharing them. Project files can contain sensitive notes, identities and excerpts from published sources.

## Compatibility and review

Release 2.1.1 reads databases and project JSON from 2.0.0, 2.0.1 and 2.1.0. Earlier measurement decisions remain intact. A 2.1.0 project keeps its reported concerns and source decisions when the underlying evidence and screening signals still match. New or changed signals put affected sources on hold, so effective counts can change. Review **Flagged evidence** before comparing results. Opening an earlier project recalculates its analysis in memory. The first successful edit stores the new version and keeps the prior body in the recovery table. Keep a separate backup before upgrading.

If another window changes the active project, use **Refresh workspace** and check your unsaved notes or screening choices. If a separate service changes the database on disk, this session refuses stale reads and writes. Preserve your local drafts, exit the old session and restart the workbench to open the saved data.

The review identifier covers the software version, current project content, retrieval and import history, and an evidence revision. Previous decisions stay in the history. Older approvals are inactive after upgrading or editing the reviewed version, even if an earlier note is subsequently restored. Unsuccessful searches and cancelled searches do not supply new evidence. Restoring an archive places its previous review statements in the detached `review_history` field of project.json. These entries are for reference only and cannot approve the new copy.

## Windows sessions

The application listens only on a loopback address. Keep the session address private. Starting the same workspace again on Windows opens the running session. Use **Exit workbench** to release the service and close its temporary address. Closing a browser tab alone leaves the service running until it has been idle for 20 minutes. An active search extends this interval.

Run `python -B py/app.py --state PATH --no-browser` to choose a separate writable workspace without opening a browser automatically. Keep independent workspaces in separate directories. Do not edit a live database or replace program files during a session.
