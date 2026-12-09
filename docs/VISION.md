# Project Vision & Purpose

This document explains why semANT exists, whose research it supports and the direction
of the project. It is not a feature inventory or an implementation plan. For the
application's current concepts and capabilities, see [CONCEPTS.md](CONCEPTS.md);
for the technical system, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Overview

**semANT** (_Sémantický průzkumník textového kulturního dědictví_) is a research project
(NAKI III, ID DH23P03OVV060) developing tools for semantic exploration of Czech textual
cultural heritage. Its primary user-facing deliverable, **Quezio** (semANT demo), is an
interactive web application for searching, reading, analysing and annotating digitised
historical documents.

Digitisation makes many historical sources available, but a researcher cannot read
an entire library to find a theme, compare its treatment across publications, or
follow its changes over time. Exact words are often only one clue: historical
terminology, different languages, changes in spelling and OCR errors complicate the
search. Meaning-based retrieval can help find relevant material that a word search
misses. It is complementary to, not a replacement for, precise textual search and
close reading.

The project consortium comprises:

- **Brno University of Technology (VUT)** — coordinator, technical development
- **Moravian Library (MZK)** — digitised document collections, domain expertise
- **Masaryk University (MUNI)** — user-experience research, bias analysis

## Goals

1. **Discovery at corpus scale.** Combine word-based and semantic retrieval with
   bibliographic and textual evidence, so researchers can both locate known material
   and discover less obvious sources.
2. **AI assistance throughout research.** Help researchers orient themselves in long
   texts and large sets of documents, ask questions grounded in sources, and discover
   themes and occurrences worth investigating. Develop assistants that can also help
   navigate the application and carry out work on collection data.
3. **Collaborative annotation and analysis.** Support building a research collection,
   defining phenomena of interest, identifying and reviewing their occurrences,
   comparing them systematically and sharing or exporting the resulting evidence.
4. **Accessibility.** Make these methods useful to historians, literary scholars,
   digital humanists, librarians and students without requiring programming or
   machine-learning expertise.
5. **Evaluate AI functions with real users.** Use Quezio to investigate how AI helps
   researchers with their actual work. Study which functions are useful, where they
   fail or mislead, and how people use and assess their results. Let these findings
   guide both application development and further research on the methods.

## Research philosophy

- **From distant reading to close reading and back.** Large-scale discovery,
  statistics and suggested patterns are starting points for investigation. Researchers
  must be able to return to individual passages and their original documents to
  interpret a pattern, check an exception or refine a question.
- **Keep evidence connected to its source.** Bibliographic information, the OCR text
  and, where available, original page images are complementary. OCR is a working
  representation of the source, not a guarantee of its wording. Generated text,
  similarity scores and classifications must not be confused with the source itself.
- **Research questions determine the scope.** A search result, a selected research
  collection and the evidence actually examined by an AI tool are different things.
  Counts, comparisons and generated answers should make their scope and limitations
  understandable rather than imply comprehensive coverage.
- **Researcher-defined meaning and scholarly judgement.** Tags and categories express
  the researcher's questions, not a single universal interpretation of the corpus.
  AI can suggest examples, groupings or interpretations and make review less
  laborious. Suggestions are not established research findings; researchers decide
  what to accept and how to interpret it.
- **Iterative, shareable work.** Researchers should be able to narrow or broaden their
  investigation, inspect and correct their evidence, collaborate and take useful
  results into other analysis tools. Not every exploratory step needs to become a
  permanent research artifact.

These are product aims and principles, not claims that every current feature fulfils
them completely. The project's work on retrieval, OCR and document structure, topic
discovery, summarisation, Czech-language models, user experience and bias supports
both the application and the evaluation of its methods.

## Target Users (Personas)

The following are research needs and illustrative workflows, not a list of promised
features.

### Media historian / analyst

Studies how the press shaped public values. Needs to compare sets of documents (for
example party newspapers and tabloids), follow themes over time, identify how
different voices frame an issue and export tagged evidence. A typical research path
starts with metadata and text search, continues through collecting and reviewing
occurrences of a theme, and ends with comparing their distribution and reading
representative or exceptional examples.

### Literary scholar

Analyses themes, narrative structures and rhetorical patterns in fiction. Needs to
compare authors, genres and periods, discover different ways a phenomenon is
expressed, and distinguish occurrences that are similar in subject but different in
function or stance.

### Art historian / curator

Researches material for exhibitions. Needs to combine exact searches for artists,
movements and names with searches by meaning, gather relevant passages and keep
their bibliographic and visual context available for later interpretation.

### Student

Investigates a question using digitised primary sources. Needs an approachable way
to formulate a query, identify relevant passages, understand the source and verify
an AI-assisted answer through its references.

### Digital humanities researcher

Uses semantic similarity, systematic coding of passages, AI-assisted annotation,
cross-document questions and quantitative analysis. Needs explicit evidence scopes,
reviewable classifications, usable exports and the ability to investigate the
limitations and biases of the methods rather than take model output at face value.

## Long-term direction

The aim is an interconnected research workspace. Corpus discovery should lead
naturally to reading and assembling evidence; annotation should lead to comparing
evidence and refining the inquiry. Research with real users will help establish
which combinations of AI assistance and researcher control support this work.

Directions for continued research and development include:

- More effective discovery and navigation by meaning and wording, including
  multi-step retrieval and the investigation of related passages.
- Linked named entities, such as people, places and organisations, as a shared layer
  of information about the corpus. Researchers should be able to find entities and
  their mentions through Explore, inspect them in the document view, and compare
  occurrences in keyword-in-context (KWIC) views. We are also exploring a knowledge
  graph connecting entities and their relationships to the mentions and sources
  supporting them.
- Faithful AI-assisted interpretation and synthesis at document and collection
  scale, with transparent evidence coverage.
- A general-purpose contextual assistant integrated into the research workspace.
  The current work on a consistent Chat assistant is a step towards an assistant
  that understands the document, collection, selections and activity the researcher
  is working with. It should be able to answer questions and take actions in the
  interface and on collection data, such as applying filters, organising evidence
  and helping create or revise annotations.
- Integration with external assistants through the Model Context Protocol (MCP), so
  researchers can work with semANT through assistants of their own choice. Public
  read-only corpus access is the starting point; the wider direction includes work
  with personal and shared collections, annotations and other research data.
- More powerful annotation and analysis of research-specific phenomena, including
  topic discovery, learning from reviewed examples and exploring alternative
  groupings. Visualisations and quantitative comparisons should support inspection
  of the underlying text, not replace it.
- Better ways to preserve, revisit, share and export research work, while keeping
  temporary exploration distinct from accepted research data.
- Guidance and usable workflows for nontechnical researchers, informed by evaluation
  with the intended users.

Some foundations already exist. The
[collection annotation and analysis workspace vision](COLLECTION_ANNOTATION_WORKSPACE_VISION.md)
describes the broader direction as a discussion proposal, including capabilities
beyond today's workspace. [CONCEPTS.md](CONCEPTS.md) describes the implemented
subset. Current work, experiments and unresolved decisions belong in the
[issue tracker](https://github.com/DCGM/semant-demo/issues), including
[Explore (#346)](https://github.com/DCGM/semant-demo/issues/346),
[linked entities and person exploration (#353)](https://github.com/DCGM/semant-demo/issues/353),
[assistant and MCP integration (#138)](https://github.com/DCGM/semant-demo/issues/138),
[collection annotation and analysis (#311)](https://github.com/DCGM/semant-demo/issues/311),
[document and collection summaries (draft #357)](https://github.com/DCGM/semant-demo/issues/357)
and the [user manual (#382)](https://github.com/DCGM/semant-demo/issues/382).
This is not a parallel backlog or a commitment to a specific release.

## Related Project Outputs

The research extends beyond the demonstration application. The original source
material comes from digitised library collections (Kramerius); OCR and logical page
segmentation work, including PERO OCR and TextBite, help turn page images into
searchable text. The application works with the resulting text; not every
upstream analysis is available for every document. Current data preparation and
maintenance are described in [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md) and
[PAGE_LAYOUT.md](PAGE_LAYOUT.md).

| Output | Description |
| --- | --- |
| **Topicer** | Software for discovering topics and suggesting topic annotations |
| **TextBite** | Logical page segmentation for historical Czech documents |
| **TextJuicer** | Evaluation of summarisation models and training smaller models from their outputs |
| **BenCzechMark** | Benchmark for evaluating language models on Czech tasks |
| Embedding study | _"A Comparative Study of Text Retrieval Models on DaReCzech"_ |

## Design Inspirations

These systems informed the project's thinking about research interfaces; the list
is not a specification of matching functionality:

- **Newton Media** — topic/tag navigation and entity filtering
- **Kramerius / Polona** — faceted search, temporal filters and bibliographic navigation
- **WebLyzard** — association clouds, trend charts and geographic visualisations
- **WolframAlpha** — structured data display and export
- **Voyant Tools** — word frequency trends and dispersion plots
- **Atlas.ti / CATMA / Taguette** — qualitative coding and document annotation
