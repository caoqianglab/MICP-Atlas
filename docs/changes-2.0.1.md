# Changes in 2.0.1

## Existing projects

Keep the application closed while replacing program files. Back up your local folder before updating. This release reads version 2.0.0 project storage. New searches use the revised rules. Existing measurements and decisions stay in their project. To compare extraction versions without merging records, start a new project and repeat the same question. Indexes and article versions can change over time.

## Review and analysis

- Search now checks simple table cells, units in row and column headings, ordered measurements in text and some control statements. It screens for thresholds, cited findings and uncertainty terms. Up to twelve candidates per paper are retained. The article and exact table location remain essential for review.
- Equal numbers reported in different pressure units within a paper receive a warning. Open the original table and text before deciding. The workbench does not choose a unit on your behalf.
- The pairing and comparison tools check study identifiers and sample labels. Regression diagnostics handle influential observations and undefined fits. Each eligible series up to the documented limit gets a separate exported chart. Closely spaced values can use an offset axis.
- The same text escaping rules protect spreadsheet exports from ambiguous leading characters. Use the project JSON for lossless restoration. The archive checker validates file membership and quantities. Base R can verify the calculations separately.

## Local workflow

Saved versions and restored copies keep decision history separate from current approvals. Reverting an edit does not restore an expired approval. A stale window offers a way to keep a draft before refreshing. Pending searches preserve note edits. Filters and pages stay in place during review. The notes shown in print use the full field contents.

[Search limitations](retrieval.md) · [Analysis and checks](analysis.md) · [Workspace and recovery](workspace.md)

