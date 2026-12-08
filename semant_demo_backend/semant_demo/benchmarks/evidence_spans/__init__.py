"""The semantic-evidence spike (#926, 740b of #740): can semANT mark the part of a result passage
that is about or answers the query, even without the query's words, reliably and fast enough?

The spike compares methods on query–passage pairs with hand-labelled evidence and writes a report;
it changes nothing in the application (docs/SEARCH_BENCHMARK.md, *Evidence spans*). The stages are
commands that exchange files (``python -m semant_demo.benchmarks.evidence_spans``):

* ``pairs``: relevant query–passage pairs from a benchmark dataset (#712's format: #730's frozen
  dataset, or a small sample written in the same format), the passage as Search shows it;
* ``label-template``: a labels file to fill in by hand (the evidence as verbatim quotes);
* ``predict``: one method's marks for every pair, timed per page of results;
* ``report``: the measures of #926 for every method, against the labels.

Pairs, labels and predictions hold corpus text: they are written outside the repository only.

Offsets are Python string offsets (code points) of the display text; the browser's UTF-16 offsets
are a concern of an integration (740c), not of the measurements.
"""
