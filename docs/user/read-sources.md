---
group: Find and read sources
order: 40
sources:
  - docs/DOCUMENT_READER.md
  - semant_demo_frontend/src/features/documents/workspace/PublicDocumentPage.vue
  - semant_demo_frontend/src/features/languageTools/LanguageToolsPanel.vue
---

# Read and check a source

A search result, annotation or AI citation is a starting point. Open the document to check
the words, their context and the source's identity before quoting or classifying them.

## Open the passage in context

From a **Passages** result, choose the book button, **View in document**. The **Document**
panel marks the result among its surrounding passages. Use **Show earlier text** or
**Show later text** when you need more context. The neighbouring passages are there to help
you read; they are not additional search matches.

Choose **Open document** for the full reading workspace. From **Documents** results, open
the title or its displayed passage directly. A citation in an AI answer also leads to its
source; follow the citation and check that the source actually supports the statement.

In the reader:

1. Check the title, author and publication details in the **Document** sidebar.
2. Read before and after the highlighted passage. **Earlier text** and **More text** extend
   the public reader when further text is available.
3. Compare important wording with the scan, when available. Use **View in digital library**
   to open the external source when that link is offered.
4. Choose the back link above the document, such as **Search** or **Chat**, to return to your work.
   The current tab keeps the search or conversation while you visit the reader. Reloading
   the reader can lose that earlier in-memory state, so save useful source links separately.

## Work with text and scans

OCR is text recognized from a scanned page. It makes searching and selecting words possible,
but can misread letters, punctuation, names or reading order. For a quotation, check the scan
and record any correction you make in your own research notes.

For a document with scans, choose **Text and scan**, **Text** or **Scan** above the reader.
On a phone, switch between **Text** and **Scan**. Use page thumbnails, the page field or the
previous/next arrows to move through the scan; use the zoom controls to inspect a word.

![The reader with Text and scan selected: the scanned page on the left, the searchable text on the right with the opened passage highlighted.](image:reader-text-and-scan)

Where text and scan are linked, clicking or selecting text locates its lines on the scan,
and clicking a scan line locates the text. The alignment can be approximate. Look at nearby
lines if the position is imperfect rather than treating an outline as a transcription.

A text-only document has no scan view. A document with scans may still have an individual
page without an image or text. If an image fails to load, try **Retry**; if no scan is
available, keep reading the text and use an external source when possible. If you quote
from OCR alone, note that you could not check the scan.

## Understand which reader you opened

The public reader shows source text and metadata, without a collection's annotations or
chats. Open a document through a collection when you want to work with that collection's
tags, annotations and AI tools. The same document can be studied in several collections
with different annotations.

A collection can include selected passages rather than the whole document. Its reader may
show surrounding text or gaps to help you interpret them. **Showing more context does not
save that text into the collection.** Check membership before annotating or asking about
material outside the included passages; see [Build and share a collection](collections.md).

If a document needs collection access, stay signed in with an account that can open that
collection and use its document link. Sharing a link does not grant another person access.

## Translate a difficult passage

1. Select a short section of text.
2. Open **Language tools → Translate** and choose the language under **Translate into**.
3. Choose **Translate the selection**. Each entry keeps the original beside the
   translation; **Show source** returns to the selected words.

The **Translate** action beside a text selection is a shortcut: it starts immediately
using the currently chosen language.

Translation is an aid to reading. Check names, dates, negation and technical terms against
the original before using the result as evidence. If the selection is too long, translate a
shorter section with enough surrounding context. Translations use the AI allowance and are
kept only in this browser tab; copy anything you need into your own notes.

## Listen while reading

Open **Language tools → Read aloud** and choose **Read the selection**, **Read from here**
or **Read the whole document**. **Read from here** starts at the first passage in view.
In a collection reader, a document reading covers only the
passages included in that collection, even when extra context is visible.

Under **Voice, language and speed**, the browser voice is free on the device; hosted voices
use the AI allowance. Check the displayed estimate before confirming a longer hosted
reading. Reading aloud keeps the source language. To hear another language, translate
first and choose **Listen to translation**. Playback and translations are reading-session
tools, not saved research records; see [Use AI assistance](ai-assistance.md).
