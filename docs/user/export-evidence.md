---
group: Organise and analyse
order: 70
sources:
  - docs/EXPORT_FORMAT.md
  - semant_demo_frontend/src/features/annotations/concordance/AnnotationExportPanel.vue
  - semant_demo_frontend/src/features/user_collections/useCollectionExport.ts
---

# Export evidence

Choose an export by the work you want to do next. Use the annotation workspace for a
spreadsheet or a defined set of annotations. Use the Collections page for an archive of
whole collections and their passage text. You must be signed in and have access to the
collection; collaborators can export as well as owners.

## Export annotations for analysis

1. Open your collection's **Annotations** tab. Set the tags, statuses, words and other
   filters you want, or check particular rows.
2. Open **Export** in the right sidebar.
3. Choose the annotations to include. Read the count beside the option before continuing.

| Option | What the file contains |
| --- | --- |
| **Selected annotations** | Your checked rows, including selected rows now hidden by filters. |
| **Current filter matches** | Every annotation matching the current query, including rows on other pages. In a meaning-based search, this becomes **Top … of the ranked result** and includes only that ranked list. |
| **All annotations in the collection** | Annotations of the statuses you choose below it: **Confirmed**, **Proposals** and/or **Rejected**. Other workspace filters do not apply. |

4. Choose **CSV (spreadsheet)** for a table you can open in a spreadsheet, or **JSON with
   manifest** to keep the export's scope, query and definitions alongside its records.
   Exporting a ranked result requires JSON so the file records that it is a top list.
5. For CSV, choose a comma or semicolon separator. Semicolon is often appropriate for
   Excel with Czech or other European regional settings. If the file opens as one long
   column, import it using the separator you selected.
6. Choose any additional **Document metadata**, passage language/classifications or
   **Provenance** you need. Then select **Download CSV** or **Download JSON**.
7. Wait for the **Saved…** message. Check the saved count and any notice about missing
   annotations or pending proposals before using the file.

Each row contains one annotation: its tag and status, marked text and left/right context,
document identifier, position and accepted attribute values. Text that is not ready can
have empty text or position fields. Additional document metadata is useful when comparing
years or libraries; provenance helps distinguish who created or reviewed the annotations.

Proposals are unreviewed evidence. If you need only your accepted findings, choose
**Confirmed** before exporting filter matches, or as the sole status for the whole
collection. Attributes retained on proposals, rejected annotations or inapplicable tags
are not accepted classifications. JSON's optional **Audit** content lists those values
separately.

## Export whole collections

Return to **Collections** and use the download icon labelled **Export collection** on a
collection's card or table row. To export several together, use the table, check their
rows and choose **Export** in the selection bar.

The download is a ZIP containing a collection file for each chosen collection and a
manifest describing the export. It includes collection information, tag and attribute
definitions, annotations of every status, passage text and contributor information.
Additional text needed to reconstruct an annotation can be included without becoming a
member of the collection. Page scans are not included.

Check your browser's download manager: the app's “Export started” message means the
download was requested, not that it finished. If nothing starts, start the export again.
Let one ZIP finish before requesting another; starting another ends the earlier download.
An interrupted ZIP is unusable and must be downloaded again.

## Make a reliable research handoff

Ask collaborators to pause edits while you export. Both export types read the collection
as it is being used; they do not freeze all values at one instant. JSON can report
annotations deleted during the export, while an interrupted workspace download saves
nothing. If you see a failure or incomplete result, check the message and retry after
edits have stopped. If the requested set is too large to export, narrow it and export
clearly labelled subsets.

Keep the file with a short note of your research question, inclusion criteria and export
date. A [saved live filter](annotations.md) can return a different set later as annotations
change. Neither export provides an in-app restore procedure or a backup of the whole
application.

For a complete worked example, follow [Annotate and export](cookbook-annotate-export.md).
