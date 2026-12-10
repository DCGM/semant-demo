---
group: Research cookbooks
order: 120
sources:
  - semant_demo_backend/tests/fixtures/corpus.json
  - semant_demo_frontend/test/e2e/attributes.spec.ts
  - semant_demo_frontend/test/e2e/annotationWorkspace.spec.ts
---

# Cookbook: annotate, compare and export

**Outcome:** two checked occurrences, classified by what their passages say,
with a spreadsheet containing exactly those occurrences.

**You need:** the **Lhota study** collection from
[Build a research collection](cookbook-build-collection.md), with all three
passages of the synthetic **Kronika obce Lhota** included. Use a fresh practice
collection so earlier annotations do not change the expected counts. You can
adapt this exercise to two occurrences in your own sources. No AI is required.

## 1. Define what you will mark

Open **Tags & attributes → Tags → Create**. Use **Person mentioned** for
**Tag Name**, **Person** for **Tag Shorthand**, and “Mark the person's name as it
appears in the passage; exclude titles such as hejtman” for **Tag Definition**.
Add **Jan Novák** as an example and choose **Create**.

This separates the words to mark from the interpretation you will record later.
Here, *hejtman* is an official title. You will mark the name, then classify the
role stated in each passage.

## 2. Mark and check two occurrences

Open **Documents & tagging → Kronika obce Lhota**. Drag across **Jan Novák** in
the passage beginning “Roku 1848”. Choose **Person mentioned** in **Select
tag**. Repeat for **Jan Novák** in the next passage, about the celebration in
Brno. Include the whole name and no neighboring punctuation.

Open the collection's **Annotations** tab. Select **Person mentioned** under
**Tags** and leave only **Confirmed** enabled under **Status**. Keep **Similar
meaning** empty. You should see two rows. Open each row and read the longer
passage in the **Annotation** sidebar; use **Edit boundaries** if needed.

## 3. Record what each passage establishes

Go to **Tags & attributes → Attributes → Create**. Name the attribute **Role
in this passage**. Describe it as “The role stated here, without carrying facts
over from another passage.” Choose **Selected tags** and select **Person
mentioned**. Enter **Official** under **Value 1**, choose **Add value**, then
enter **Not stated** under **Value 2**. Leave **Allow multiple values per
annotation** off and choose **Create**.

Return to **Annotations** and choose **Role in this passage** under **Show
attributes**. Use the first occurrence's attribute cell to choose **Official**:
its context says “hejtman Jan Novák”. Assign **Not stated** to the occurrence in
the celebration passage, which says he left in the morning. Each choice saves
immediately. A role known from elsewhere is a different research question.

## 4. Compare and save the working view

Choose **Statistics**. The attribute distribution should show one **Official**
and one **Not stated**, among two confirmed annotations. Inspect a linked count
to see which occurrence it represents, then remove the added attribute filter
to return to both occurrences.

Open the bookmark-shaped **Saved filters** menu and choose **Save current
filters…**. Name it **Confirmed people in Lhota**. Reopening this filter later
will find the annotations that match then; it does not freeze these two rows.

## 5. Export the intended evidence

Return to **List**. Check that the summary still shows the two confirmed
**Person mentioned** annotations, with no similarity ranking or extra filter.
Open **Export**, choose **Current filter matches**, then **CSV (spreadsheet)**.
Leave **Document metadata** enabled so the file includes the source title, and
choose **Download CSV**.

Open the downloaded file in your spreadsheet application. Check for two data
rows, both with **Jan Novák**, the source title, distinct contexts, and their
different **Role in this passage** values. If characters look wrong, import the
file as UTF-8. Keep a note of your tag definition and why you chose the two
classifications alongside the file.

If the count differs, check tag, status, document and attribute filters before
exporting. A checked selection and the current filter are different export
choices; use [Export evidence](export-evidence.md) to choose between them.
