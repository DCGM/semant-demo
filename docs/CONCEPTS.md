# Application concepts

This document describes the concepts and research workflows in the current semANT
demonstration application, Quezio. It is the shared conceptual reference for
researchers, developers and agents, independent of storage and implementation
details. It describes implemented behavior in the repository, not a particular
deployment or every feature envisioned in [VISION.md](VISION.md).
For procedures and precise contracts, follow the linked feature guides.

## Source material: corpus, documents and passages

The **corpus** is the indexed body of text documents. Its **public corpus** is the
part available for discovery and reading without a collection. Not every document
in the system is public.

A **document** represents a source, such as a digitised book or newspaper issue.
It has its own identity and bibliographic metadata (title, author, publication date,
source library, language and other available information). Metadata may be incomplete
or uncertain.

The text of a document is represented by an ordered sequence of **chunks**. A chunk
is a unit of stored text used for retrieval and as a stable reference to the source;
in Explore it is called a **passage**. A passage is not an entire document or
necessarily a paragraph or page. A chunk may cross a page boundary. An annotation
can cover a smaller or longer text span, including across chunk boundaries.

For digitised sources, OCR is the text representation obtained from page images.
The document reader lets researchers read that text and inspect the corresponding
scans. The correspondence can be exact at line level, approximate, or unavailable;
the source image can expose OCR errors. Display transformations, translation and
AI-generated explanations are distinct from the original stored text. Uploaded
plain-text documents are text-only; no page images are invented for them.

Three kinds of description have different meanings:

| Description | What it describes |
| --- | --- |
| Document metadata | The source as a whole, e.g. its publication year or bibliographic language |
| Passage classifications | Properties of the text passage, e.g. its language or a configured text category |
| Tags and annotation attributes | Researcher-defined phenomena and classifications of particular occurrences in a user collection |

Passage language is not necessarily the document's bibliographic language. Missing
metadata or classifications are not evidence of absence. See [PAGE_LAYOUT.md](PAGE_LAYOUT.md)
and [SEARCH_FILTERS.md](SEARCH_FILTERS.md).

## Discovering material: Explore and Search

**Explore** is the discovery workspace. It combines search by words and meaning with
document browsing, filters and visualisations. A text query can use lexical,
semantic or hybrid retrieval. Document filters concern source metadata; passage
filters concern the chunks' own properties. A collection can narrow the discovery
scope; other accessible collections are not silently included.

The two results modes answer different questions:

- **Passages:** Which individual passages match? Each returned passage must satisfy
  the applicable filters, including all passage filters on that same passage.
- **Documents:** Which documents qualify, and which of them are most relevant?
  Without a text query this is browsing the matching documents. With a query,
  bibliographic matches and the best matching passages help rank distinct documents.
  A document's passage filters concern the properties found among its chunks:
  different chunks can satisfy different filter dimensions. The best passage for
  the text query need not itself satisfy all those dimensions.

For example, a document containing a Czech passage and a different German passage
classified as narration may qualify for document filters requiring Czech text and
narration, even when neither passage satisfies both conditions. Document-level
passage filters depend on previously computed categorical aggregates; these can
be missing or out of date.

Keep these populations distinct:

| Term | Meaning |
| --- | --- |
| Matching / eligible population | Records within the applicable access and collection scope that satisfy the applied filters |
| Ranked results | Results retrieved for a text query, in relevance order; a bounded ranking need not exhaust the eligible population |
| Loaded results | The part of the results fetched for display; loading more does not by itself change the ranking |
| Selection | The results explicitly chosen by the researcher for a subsequent operation |

Editing a draft query is not the same as applying it. Opening a passage for reading
is not the same as selecting it. A search link or restored criteria are a way to run
the search again, not a frozen copy of its results.

Visualisations must be interpreted using their actual counting population. In
filter-only Documents browsing they describe matching documents; with a text query
they describe the retrieved ranking, not the entire corpus or all eligible records.
Counts of passages, distinct documents and annotations are not interchangeable.
Groups can overlap when a record has several values (for example several languages
in a document). **Corpus overview** is the separate overview of the public corpus.

Collection tags do not act as corpus passage-search filters. The annotation
workspace has its own annotation filters. See [EXPLORATION.md](EXPLORATION.md)
and [SEARCH_FILTERS.md](SEARCH_FILTERS.md) for precise behavior.

## Collections: assembling research evidence

A **user collection** is a named working set of source documents and included
passages. The researcher can add a document or only particular passages of it.
Membership at document level and passage level are distinct: a linked document may
have only a subset of its passages included, or remain linked without included
passages. Collections refer to source text rather than copying and editing that text.
One source can participate in several collections, each with its own research data.

For example, a researcher may include three relevant passages of a newspaper issue.
Opening that issue in the reader can show the rest of the document for context.
That does not make the remaining passages members of the collection or part of a
collection-scoped passage search or document chat. Reading context, inclusion in
the research set and the evidence actually analysed are separate concepts.

### Access and collaboration

Two questions must remain separate: **may I read this source?** and **may I read or
change this collection's research data?**

- Public documents can be searched and read anonymously. Restricted documents and
  documents whose access is unknown are not exposed by unscoped corpus discovery,
  even to signed-in users. A nonpublic document can be read through a collection
  that the user may read and to which the document belongs. Its full text can be
  read through that route, including passages not selected into the collection.
- A collection is accessible to its owner and the users it is shared with. Both
  can annotate and maintain its tag and attribute definitions; the owner manages
  membership and sharing. Seeing a public document does not grant access to
  somebody else's annotations of it.
- An owner may upload private plain-text documents to a collection. They do not
  enter the public discovery scope. An owner may also add a source already readable
  through another accessible collection; for a restricted source this creates a
  separate access route through the target collection, not a copy or transfer of
  the source. It can survive revocation of the original share.
- Removing access or membership removes the corresponding access route. Collection
  annotations can outlive a removed source link; their existence is not permission
  to open unavailable source text.

A source or collection identifier alone is never permission. These are the
application's access rules, not a statement of copyright or reuse rights at the
source library. For exact permissions and edge cases, see
[ADR 0007](adr/0007-access-and-collaboration.md) and [TEXT_UPLOAD.md](TEXT_UPLOAD.md).

## Annotations: defining and reviewing phenomena

A **tag** is a collection-specific label and definition of a phenomenon the researcher
wants to identify, such as _Political statement_, _Place mentioned_ or _Narrative
shift_. A tag is not an automatically generated corpus classification.

An **annotation** (or occurrence) applies a tag to a precise span of the source text.
Two occurrences of identical words in different positions remain distinct. The span
is anchored in the original stored text, not in a generated summary or translation.

An annotation has a review state: confirmed (positive), an AI proposal awaiting
review, or rejected (negative). Review state is separate from **provenance**: who or
what created the occurrence, who reviewed or edited it, and associated history or
run information where available. Confirming an AI proposal does not make its origin
manual. A proposal's explanation or confidence is an aid to review, not proof.

An **attribute** further describes an occurrence using collection-defined values.
For example, the tag _Political statement_ might have attributes for speaker type,
topic and stance. Attributes apply to specified tags and can allow one or several
values. Only approved annotations have accepted attribute assignments. An unassigned
attribute differs from an explicitly assigned _unknown_ or _not applicable_ value
when those values have been defined.

The collection's **annotation workspace** brings these occurrences together. Its
concordance (KWIC, key word in context) treats one annotation as one row, showing the
annotated text and surrounding context. Researchers can search, filter and rank
annotations, inspect the source, review and correct proposals and assign values.
Proximity filters relate occurrences by their position in the original document,
rather than by how close they appear on screen. Unavailable positions cannot
establish a match or prove absence.

The workspace's list and statistics describe a defined annotation query; semantic
or hybrid ranking may return only the best matches. Selection is a choice of
particular occurrences for an operation. Counts of reviewed annotations, proposals
and rejected examples must be distinguished. Attribute distributions count accepted
assignments on eligible annotations; multi-valued attributes can contribute to
more than one category. A distribution of retrieved occurrences is not a measured
frequency in the entire source corpus.

See the [annotation sections of ARCHITECTURE.md](ARCHITECTURE.md#tags-and-tag-spans-featuresannotations-adaptersweaviatespanspy-adaptersweaviatetagspy)
and [ADR 0011](adr/0011-collection-attributes.md). The broader
[collection workspace vision](COLLECTION_ANNOTATION_WORKSPACE_VISION.md) includes
research ideas beyond the current tools.

## AI assistance: scope, evidence and interpretation

AI can help find, describe and interpret evidence. An AI tool's **scope** is the
material it is permitted and intended to work on for the current task. Its
**evidence** is the material actually given to the model. The two need not be equal.

| Current tool | Intended source scope |
| --- | --- |
| Search chat and summary | The passage search's ranked results, or the user's explicit selection within them. Not all records matching the query or filters. |
| Document chat and summary | The document's passages included in the active collection, not necessarily the entire document visible in the reader. |
| Discuss this span | The active annotation, its tag and limited surrounding source context. That context can extend beyond included passages, but the annotation's anchor passage must still belong to the collection. |
| Chat Assistant (corpus Q&A) | Retrieves from the public corpus, narrowed by its filters; some configured strategies may also use separately identified web sources. |

Small scopes can fit substantially or entirely in the model's input; larger ones
require evidence selection. Search chat can select relevant results within the
ranking or use its highest-ranked passages. Document chat can search within the
document scope or read a particular part, taking the user's text selection into
account. Bounded adjacent context may accompany retrieved results; in Search chat
that context belongs to a result, not a new independently selected or citable result.
Opening a citation does not change the selection. Summary actions currently use a
bounded initial part of their scope, not necessarily a synthesis of all its text.

A citation connects an answer to a supporting source; it helps the reader verify
an interpretation but does not guarantee its correctness. Contextual chat's coverage information
distinguishes all, partial and retrieved evidence. Questions with sparse or
incomplete evidence cannot establish an exhaustive conclusion. AI assistance is
also limited by provider availability and daily AI allowances.

Text translation operates on supplied text. Its output is a reading aid, not
replacement source text. AI tagging proposes annotations for the requested tags
and source scope; saved proposals remain visible for review even if the request
ends early. Such a run is not an unattended background job.

The collection-wide chat service is implemented, but its collection-page interface
is still pending ([#247](https://github.com/DCGM/semant-demo/issues/247)); it is not
listed here as an available workspace tool. See [CHAT.md](CHAT.md) for actual
evidence-selection strategies and coverage. [MCP.md](MCP.md) describes the separate
read-only public-corpus tools for external AI clients.

## What is saved, and what is temporary?

Collections, membership, tags, annotations, review decisions, accepted attributes
and their definitions are durable research data. The application also saves
provenance and AI suggestion run history where available.

A **saved live filter** in a collection's annotation workspace preserves a named
query and view settings. Reopening it evaluates the query again against current
annotations; it does not freeze identities, values or counts. It is shared with
authorized collection readers. Unsaved filters, sorting, focused items and
selections are exploration state, not independent durable evidence sets.
Fixed saved selections and saved analysis artifacts are not assumed to be available.

Interactive AI conversations and answers are not server-persisted scholarly
artifacts; some conversation or navigation state is kept locally in the browser,
with feature-specific lifetimes. A document chat may be restored in the same
browser, which is not the same as sharing a persistent research result.
The history of an AI suggestion run is distinct from a saved conversational answer.

Two different meanings of **summary** are important:

- A natural-language summary is a generated interpretation of source text, with
  the evidence limits described above.
- Document-level categorical aggregates (also called document metadata summaries)
  record the passage-category values found in a document. They enable document
  filtering and distributions, are maintained separately, and may be stale.
  They are not prose summaries and are not evidence of an AI having read the whole
  document.

## Putting the concepts together

Consider a historian investigating education reform in historical newspapers.
The following example is illustrative, not a prescribed research procedure.

1. **Discover and inspect:** Search by reform-related words and meanings, narrow
   by publication period, compare ranked passages or documents, and check their
   wording against source scans where available.
2. **Collect:** Assemble a collection of relevant sources or passages. Its membership,
   rather than the last search query, defines the working evidence set.
3. **Annotate and review:** Define a tag such as _Political statement_, mark
   occurrences, review suggested annotations and classify approved occurrences
   by speaker type or stance. Return to the wider source when the short context
   is insufficient.
4. **Analyse and export:** Compare the collection's annotation distributions and
   source dates, inspect selected examples and save a useful live filter. Ask
   questions in the appropriate available AI scope; check the cited sources and
   coverage before incorporating answers into the interpretation.

These activities are iterative: an unexpected occurrence may lead to a new search
or a refined tag definition.

There are two different export purposes. A **collection export** (ZIP of JSON)
includes the collection's research data and source passages for subsequent
analysis or dataset preparation. An **annotation workspace export** (CSV or JSON)
provides the annotations of the current filtered query with their text, context
and source information. They are not interchangeable. An export records data
read during that operation; it is not a transactional snapshot of a collection
under concurrent editing. See [EXPORT_FORMAT.md](EXPORT_FORMAT.md).

This conceptual reference complements, rather than replaces, the planned
[version-matched user manual (#382)](https://github.com/DCGM/semant-demo/issues/382),
which will provide feature instructions, a user-facing glossary and reproducible
research cookbooks. Reuse these definitions there rather than creating a separate
conceptual model. Technical details and exact limits belong in the feature and
[architecture](ARCHITECTURE.md) documentation.
