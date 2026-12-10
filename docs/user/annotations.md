---
group: Organise and analyse
order: 60
sources:
  - docs/COLLECTIONS_AND_ANNOTATIONS.md
  - semant_demo_frontend/src/features/annotations/concordance/ConcordanceToolbar.vue
  - semant_demo_frontend/test/e2e/annotationWorkspace.spec.ts
---

# Annotate and compare evidence

Annotations connect your interpretation to exact words in a source. Work in a
collection you own or one shared with you. A **tag** names the phenomenon you
are studying; an **annotation** marks one occurrence; an **attribute** records a
classification of that occurrence.

For example, the tag *Person mentioned* might mark a person's name. An attribute
*Role in this passage* could distinguish *Official* from *Not stated*. Those are
your research decisions, not facts semANT infers from the tag's name.

## Define a tag and mark an occurrence

1. Open **Tags & attributes → Tags** and choose **Create**. Enter a **Tag Name**
   and a short **Tag Shorthand** for its label. In **Tag Definition**, describe
   what should count and what should not. Add examples when they help your
   collaborators decide consistently, then choose **Create**.
2. Open **Documents & tagging**, then the document you want to read.
3. Drag across the words to annotate and choose the tag in **Select tag**. The
   marked words and a tag label appear beside the text. A manual annotation is
   **Confirmed** immediately.
4. Read the surrounding passage to check that the selection and tag are right.
   Click the marked text or its label to change the tag or remove the annotation.

If the reader says **Tagging with:** followed by a tag, each new text selection
is tagged immediately. Use **Stop tagging with this tag** beside the banner to
return to choosing a tag for each selection. Viewing extra context does not add
it to the collection; ask the owner to include a passage before starting an
annotation there.

## Inspect and review in Annotations

The collection's **Annotations** tab brings occurrences from different documents
into one list. This is a *KWIC* view—“keyword in context”: each annotated passage
is aligned between its left and right context. The centre can contain a phrase
or sentence, not just one keyword.

![The Annotations tab: filters for tags, review status and words above a list of annotated words, each between its left and right context, with its tag and source.](image:annotations-workspace)

Click a row to inspect the annotation and a longer passage in the **Annotation**
sidebar. Opening a row does not check its selection box. Use **Edit boundaries**
if the wrong words were marked, or the tag control to change its classification.

The **Status** controls distinguish:

| Status | Meaning |
| --- | --- |
| **Confirmed** | Created by hand or accepted during review. It still represents a research judgment. |
| **Proposals** | AI suggestions awaiting review. |
| **Rejected** | Occurrences kept as negative examples after rejection. |

Confirmed annotations and proposals are shown initially. Rejected ones appear
when you enable that status. Read a proposal in context before choosing
**Confirm** or **Reject**. Rejecting keeps the record; **Delete** removes it.
See [AI assistance](ai-assistance.md) for generating and checking proposals.

## Find the occurrences you need

- **Tags** and **Status** narrow the list to your research categories and review
  state.
- **Contains words** requires every entered word to occur in the chosen **Search
  in** area: annotation, surrounding context or both. It also matches parts of
  words, ignores case and keeps diacritics significant. It does not search for
  an exact quoted phrase. Check spellings and OCR errors when a result seems
  missing.
- **Similar meaning** ranks matching annotations by a description of what you
  want. It can be combined with **Contains words**. **Find similar** in an open
  annotation's sidebar uses that annotation as the example.
- **More filters** includes source documents, publication years, titles,
  libraries, document languages, attributes and proximity to other annotations.
  On a phone, open **Filters** to see the form.

Read the result summary. A **top** result is a limited ranked set, not every
matching occurrence; annotations that cannot be ranked are reported separately.
Clear the similarity search to return to the complete filtered list. Filters
combine, so remove an active filter chip when diagnosing an empty result.

## Classify confirmed annotations

In **Tags & attributes → Attributes**, choose **Create**. Give the attribute a
name and definition, choose the tags it applies to, and add its allowed values.
Allow multiple values only when your research method permits several answers for
one occurrence. **Unknown** can mean you assessed it but could not decide;
**Not applicable** can mean the question does not apply. An unassigned value
means no value has been recorded.

Return to **Annotations** and choose the attribute under **Show attributes**.
Use a confirmed row's attribute cell, or its sidebar, to assign a value. The
choice is saved immediately. **More filters → Attributes** then lets you find
that value or occurrences still unassigned. Retiring a value prevents new
assignments while preserving existing work.

## Compare, select and return later

Choose **Statistics** to compare the current results by tag, status, source or
available attributes. Check the stated population: a ranked view counts only
its top results, while attribute distributions count confirmed annotations of
the tags the attribute applies to. Several values on one annotation can make
value counts add up to more than the number of annotations. Click a linked count
to inspect its occurrences.

Checkboxes create a temporary selection. **Select all matches** includes matches
beyond the visible page; **Select these top…** selects the ranked set only.
Changing filters does not remove previously checked annotations. Check the
selection bar's hidden-item count before a bulk review or export, and use
**Clear selection** when starting a different task.

To review several occurrences together, use **Confirm** or **Reject** in the
selection bar; each button names how many annotations it will affect.
**Assign attribute to…** applies a classification to the selected annotations.
Check that count and any hidden selections before continuing.

The bookmark-shaped **Saved filters** menu offers **Save current filters…**.
This saves your filters, order and attribute columns for later visits, not a
frozen list of annotations. These are **live filters**: opening one reruns its
query against the current collection. Your saved annotations and attributes
persist independently of the temporary list and selection. [Export](export-evidence.md) when you need a file
of the evidence you are analyzing now.

If a bulk operation partly succeeds, read its result before retrying. Successful
changes remain saved. **Show changed** helps inspect annotations edited by
someone else; do not overwrite their work without reviewing it. **Undo**, when
offered, reverses the last eligible review or boundary edit in the current
session. Deletions and attribute assignments have no undo.

Follow the [annotate and export cookbook](cookbook-annotate-export.md) for a
small example from definition to a spreadsheet.
