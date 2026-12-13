# Entity import fixtures (#945)

`final/` and `older/` hold region `r010` (six lines) of page `b4c5a32c-58dd-11eb-b62d-001b63bd97ba`
of the public document `00002767-5c8a-44e8-9011-43eba6d1ea8f` (Gablonzer Anzeiger, 1900) of the
shared test store, as two PeopleGator snapshots wrote it (PeopleGator 8fe8b7e, identity instance
`peoplegator:tb-local-v3`):

- `final/`: the snapshot of the first real import (run `semant-run-2026-12-12`, retry pass);
- `older/`: the same detections before the retry pass, where `Hein` and `H. Stieglitz` were not
  linked yet.

Only each line's `id`, `custom` (with `text_entities`) and `TextEquiv/Unicode` are kept; the
mention offsets, names and identity wrappers (LLM-written descriptions included) are unchanged.
They cover a multipart mention across a line break (`Franz` / `Scholz`), linked mentions,
unresolved mentions with a wrapper but no `peoplegator_id` (`Ed. Weiß`, `E. Görtz`) and a link
added by a newer snapshot. The synthetic cases are built in `tests/entity_import_support.py`.
