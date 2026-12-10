# Application concepts

Quezio, semANT's research application, helps researchers investigate digitised texts:
find relevant material, read sources in context, collect passages, and annotate them
for comparison and analysis.
For example, a historian studying education reform might search newspapers from a
particular period, gather passages discussing the reform, and compare the arguments
made by different speakers.

This guide explains how the application's main concepts fit together. It provides
an introduction for researchers and for contributors, including agents, learning
the application. [VISION.md](VISION.md) explains the project's aims and future
direction; [ARCHITECTURE.md](ARCHITECTURE.md) explains the technical system.

## Sources: corpus, documents and passages

The **corpus** is the body of text documents indexed by Quezio. A **document** is a
source such as a book or a newspaper issue. Its bibliographic metadata, including
title, author, publication date and source library, helps researchers identify the
source and place it in context.

A document's text is divided into **passages**, called **chunks** in the code and
technical documentation. Passages make it possible to find and work with relevant
parts of a long document. Each passage remains connected to its source document.
Passages also have attributes, such as language or text type, that help describe
and find their content. A newspaper's bibliographic language and the language of
an individual passage can differ, for example in a multilingual issue.

A document's metadata can also list the languages and text types found in its
passages. These categories help filter and compare sources; AI-written summaries
give an overview in prose to help researchers decide what to read closely.

For digitised books and newspapers, the searchable text comes from optical
character recognition (**OCR**) of page scans. The document reader brings this
text and the available scans together. Reading the surrounding text helps explain
a passage; checking the scan helps verify the wording and see the original layout.
Documents uploaded as plain text have no accompanying scans.

## Finding material with Explore

**Explore** brings together search, filters and visualisations. Searching by words
helps locate particular names or expressions; searching by meaning helps find
related ideas expressed in different words. Filters narrow the material using
bibliographic metadata and passage attributes. Our historian might restrict the
publication period and look for Czech passages about school reform.

Explore offers two ways to examine the results. **Passages** puts relevant excerpts
in the foreground, helping the researcher judge individual examples. **Documents**
helps identify sources worth investigating, such as which books or newspaper issues
discuss the topic. Either view leads to the document reader for closer reading.
Charts help examine patterns in the results, such as their distribution over time
or across source libraries.

The results of a search are a starting point for investigation. The researcher can
inspect them, refine the search, or select passages for further work. A result list
ranked by relevance is useful for finding examples; it does not by itself establish
how common a phenomenon is throughout the corpus. The researcher builds a more
deliberate set of material in a collection.

## Collections: a workspace for an investigation

A **collection** brings together documents and the passages included from them,
along with the researcher's tags, annotations and annotation attributes. Researchers
can add whole documents or selected passages. The collection gives an investigation
a place to develop: researchers gather material, define what they want to study,
record observations and compare them.

The historian could collect discussions of education reform from several newspaper
issues and return to each full document when more context is needed. The surrounding text
helps interpret the selected passages; it does not become part of the collection
simply because it was opened in the reader.

### Tags, annotations and attributes

A **tag** names and defines a phenomenon to look for, such as *Argument about
education reform*. An **annotation** marks a particular occurrence of that phenomenon
in the source text and assigns the tag to it. An **annotation attribute** describes
that occurrence in more detail, using values defined for the collection.

For the historian's investigation, these might be:

| Concept | Example |
| --- | --- |
| Tag | *Argument about education reform*, with a definition of what counts as an argument |
| Annotation | The sentences in a newspaper article that express one such argument |
| Annotation attributes | *Speaker role*: teacher; *Stance*: supports reform |

Tags and annotation attributes express the researcher's questions. They belong to
the collection, so different investigations can use different definitions when
studying the same sources. They are separate from the bibliographic metadata and
passage attributes supplied with the corpus.

Researchers can mark occurrences themselves or ask AI to propose them. Proposals
can be inspected in their source context, corrected, confirmed or rejected.
Confirmed annotations provide the material for classification and analysis; rejected
proposals remain distinguishable from accepted examples. The annotation's recorded
origin shows whether it began as a manual observation or an AI suggestion, even
after review.

### Sharing research material

Public documents can be searched and read without an account. Collections belong
to signed-in users and can be shared with collaborators, who can work on their
annotations, tags and attributes. The owner manages which passages are included
and who the collection is shared with. Reading a public source does not reveal
other researchers' collections or their annotations.

A collection can also contain privately uploaded text documents. Sharing the
collection allows collaborators to work with those texts; the upload does not
add them to public corpus discovery.

## Comparing occurrences in the annotation workspace

The collection's **annotation workspace** brings occurrences from its documents
together. Its **KWIC** (key word in context) view shows each annotation with the
text immediately before and after it. This makes it possible to compare many
examples while keeping their wording visible, and to open a source when a short
excerpt is insufficient.

The historian can use tags and attribute values to find, for example, arguments
supporting reform made by teachers. Searching and filtering the annotations helps
review related examples, refine their classification and compare groups. Statistics
describe the annotations being examined, while the individual occurrences provide
the evidence needed to interpret those numbers.

The process is iterative. Reading an unexpected argument might suggest a new tag,
a more useful attribute, or another search for material to add to the collection.
A **saved live filter** preserves a useful set of annotation-search criteria for
reuse. Applying it later finds the annotations that meet those criteria at that
time, including changes made since the filter was saved.

## AI assistance during research

AI tools support several parts of this work. The **Chat Assistant** helps investigate
questions through the public corpus. Contextual chats help examine search results,
a collection, a document within a collection, or an individual annotation. Summaries
and translations can help researchers orient themselves in the text, and AI tagging
can suggest occurrences for review.

The material a chat works with depends on where it is opened and what the researcher
has selected. Search chat works with the passage results, or the selected subset.
Collection chat draws on its passages and basic information about the collection;
document chat works with the passages of that document included in the collection.
This connects the question to the material assembled for the investigation.

An answer may use only part of that material, particularly for a long document or
a large collection. Its cited passages and coverage information help the researcher
check what supports it. A useful answer can suggest an interpretation or a new
question; checking the source and deciding what to record remain part of the
research work.

External assistants can use Quezio's public-corpus search and text retrieval through
[MCP](MCP.md) (Model Context Protocol). This lets researchers work with those sources
in an assistant of their choice.

## Keeping and taking work further

Collections retain the documents and passages added to them, together with tags,
annotations, review decisions and attribute values, so the investigation can continue
over time. Adding documents or passages to a collection or recording annotations
makes them part of the saved research material.

Selections in result lists and unsaved filters in the annotation workspace are
temporary. Chat conversations have a separate lifetime from the collection's saved
evidence: some last only for the current page or session; document and collection
chats are kept for a limited time in the current browser. See
[conversation lifetimes](CHAT.md#conversations) for details.

Exports let researchers continue analysis in other tools. A **collection export**
contains the collection's annotations and definitions together with their source
passages. An **annotation workspace export** provides a table of the annotations
being studied, with their text, context and source information. This supports uses
such as comparing classifications or preparing a dataset for further analysis.

## Further reading

The feature guides describe detailed behavior and constraints for contributors.
Use them when implementing or investigating a particular feature:

| Topic | Reference |
| --- | --- |
| Search, result views and visualisations | [Explore](EXPLORATION.md) and [search filters](SEARCH_FILTERS.md) |
| Source text and page scans | [Document reader](DOCUMENT_READER.md), [Page layout](PAGE_LAYOUT.md) |
| Annotations and attributes | [Collections and annotations](COLLECTIONS_AND_ANNOTATIONS.md) |
| Sharing and private documents | [Access and collaboration](adr/0007-access-and-collaboration.md) and [text upload](TEXT_UPLOAD.md) |
| Chat scope, evidence and available tools | [AI chats](CHAT.md) |
| Export contents and formats | [Export format](EXPORT_FORMAT.md) |

For a brief overview of current features inside the application, open **About** in
the main navigation. Step-by-step Help and research cookbooks are being developed under the
[user manual roadmap](https://github.com/DCGM/semant-demo/issues/382). The
[project vision](VISION.md) describes future directions, including linked entities,
broader assistant integration and research with real users.
