---
group: Organise and analyse
order: 50
sources:
  - docs/COLLECTIONS_AND_ANNOTATIONS.md
  - docs/TEXT_UPLOAD.md
  - semant_demo_frontend/src/features/documents/DocumentsTable.vue
---

# Gather sources in a collection

A collection keeps the documents and passages for an investigation together with
your tags, annotations and classifications. Sign in to create one or work in a
collection shared with you.

## Create and reopen your workspace

1. Open **Collections** and choose **Create**.
2. Give the collection a name you will recognize later. Use **Collection
   Description** to record the research question and what belongs in it.
3. Choose **Create**, then open the collection.

Return through **Collections** whenever you want to continue. **My**, **Shared
with me** and **All** distinguish your collections from collaborators' work;
the search field helps find one by name. Changes to collection membership and
annotations are saved as you make them. You do not need to keep the browser open
to preserve saved work.

## Choose whole documents or particular passages

Only the collection owner can add or remove sources. Choose the action that
matches what you want to keep:

| Your aim | What to do |
| --- | --- |
| Read and annotate a whole document | In **Documents & tagging**, choose **Add from Library**, find the document and use its **Add document to current collection** button. To complete a partly included document, use **Add Documents** in Document search. |
| Gather passages found during a search | In **Document search → Passages**, check the relevant results. In the selection bar, choose your collection under **Select Collection**, then **Add Chunks**. “Chunks” means the passages represented by those result cards. |
| Gather every passage of documents found in a search | Select relevant passage results, choose your collection and use **Add Documents**. This includes all passages of their source documents. |

After adding, return to **Documents & tagging**. A document's count under **Usage in
collection**, such as **1 / 3**, shows how many of its passages are included out of its total.
A document listed here may therefore be only partly included.

![Documents & tagging of a collection: each document's Usage in collection shows its included passages out of its total, then its annotations and tags.](image:collection-documents)

Open its title to read and annotate it. **All chunks** reveals the rest of the
document for context; it does not add that text to your collection. **Collection
only** hides this extra context again. To include an extra passage, use **Add to
collection** in the narrow control column beside the text, called the **chunk
gutter**. Use **Show chunk gutter** if it is hidden.

The collection's **Explore** button opens a search within this collection. Check
the scope before interpreting results: included passages and their source
documents are different sets. See [Find sources](search.md).

## Add your own text

In **Documents & tagging**, choose **Upload text documents**. Select UTF-8
plain-text `.txt` files; a PDF or a word-processing document must first be
converted to plain text. The dialog explains any file it cannot accept.

Each file becomes a new private document. Its filename supplies the title unless
you provide **Metadata CSV (optional)**. Use **Download the CSV template** to
add titles, authors, publication years and languages. Keep filenames in the CSV
identical to the files selected for upload; a language can be a code such as
`cs` or `ces`.

Choose **Upload** and keep the dialog open until it reports the outcome. Open a
successfully added title from the result list. Uploaded text has no page scans.
It is accessible through collections containing it, to their owners and shared
users; it does not appear in public Document search.

If the upload reports invalid files, correct them and choose them again. For a
partial success, retry only files not added and supply a CSV containing only
those files. If a result is **Unconfirmed**, reload the collection before retrying:
the document may already be there. Uploading the same file again creates another
document. If upload is unavailable on the server, the dialog explains this;
changing the file will not resolve a server availability problem.

## Work with someone else

Open **Members**, search for the person's username or name, and choose **Share**
beside the intended account. The person must already have an account. They can
find the collection under **Shared with me**.

Shared users can read, annotate, review, define tags and attributes, and export
the collection's research data. The owner additionally controls source
membership, collection details, sharing and deletion. This is collaboration on
the same saved annotations, so agree on tag definitions before dividing the work.

Sharing also exposes private documents in the collection. A collaborator can
add a readable document to a collection they own; removing the original share
does not revoke that separate access. Share sensitive material only with people
who should be able to retain it.

## Remove sources deliberately

Use **Remove document from collection** in **Documents & tagging**, or **Remove
from collection** beside an individual passage in the reader. These actions
change this collection's contents. Existing annotations remain collection data;
removing a source is not a way to delete its annotations.

Read any partial-operation message and reload the collection to check what
remains before repeating the action. Deleting a collection is different: it
deletes its research work too. [Export the evidence](export-evidence.md) you need
before deleting it.

Try the [build a collection cookbook](cookbook-build-collection.md), then
[annotate and compare evidence](annotations.md).
