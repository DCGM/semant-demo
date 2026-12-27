"""Synthetic identities and located mentions (#948) for the development store (``make dev-up``) and
the browser-test server. Separate from ``tests.seed.insert_corpus``, which the integration tests
share: their corpus has no identities and only public documents.

The cases, by constant:

- ``NOVAK`` and ``NAMESAKE``: two people named Jan Novák, told apart by description and years; the
  first has an alias and Wikidata / NKČR ids (made up), two mentions in one public document and one
  in the restricted document;
- ``MARIE``, ``ZDENKA`` (a name in decomposed characters): identities without any external id;
- ``FORGOTTEN``: no mention, no description; ``HIDDEN``: mentioned only in the restricted document;
- an unresolved mention ("Karel" in *Dopisy z Prahy*).

Two more public documents are only in the development store (``memoir``): the browser tests count the
corpus' three.

- ``MEMOIR``: ``NAMESAKE`` is mentioned over two lines, ``KAREL`` across a chunk boundary and ``ANNA``
  more often than one page of a list holds;
- ``TOWN_BOOK`` (#996): its first chunk mentions ``ANNA``, ``KAREL`` and the ``RESIDENTS``, more
  identities than a result shows at once; its last one, about a flood, mentions nobody, so a search
  for *povodeň* finds the document by a passage far from the people it is filtered by.
"""
from collections.abc import Sequence
from uuid import UUID, uuid5

from weaviate import WeaviateAsyncClient
from weaviate.classes.data import DataObject

from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.features.annotations.derivation import SpanSource, derive
from semant_demo.features.annotations.offsets import utf16_offset
from semant_demo.features.annotations.schemas import AnnotationChunk
from semant_demo.features.documents.positions import chunk_positions, word_count
from tests.corpus import Corpus
from tests.fakes import SECOND_VECTOR, fake_embedding, second_embedding

NAMESPACE = UUID("5e3a0000-0000-4000-8000-0000000e4000")

NOVAK, NAMESAKE, MARIE, ZDENKA, FORGOTTEN, HIDDEN, KAREL, ANNA = (
    UUID(f"5e3a0000-0000-4000-8000-0000000e41{i:02d}") for i in range(1, 9))

ENTITIES: dict[UUID, dict] = {
    NOVAK: {"name": "Jan Novák", "aliases": ["J. Novák", "Johann Nowak"], "description": "hejtman, za svého úřadu "
            "navštívil Lhotu", "birthYear": 1801, "deathYear": 1875, "wikidataId": "Q999999999", "nkcrId": "xx0000001"},
    NAMESAKE: {"name": "Jan Novák", "description": "lékař ve Lhotě", "birthYear": 1832},
    MARIE: {"name": "Marie Pisatelová", "description": "adresátka dopisů z Prahy"},
    ZDENKA: {"name": "Zdeňka"},
    FORGOTTEN: {"name": "Božena Zapomenutá"},
    HIDDEN: {"name": "Petr Skrytý", "description": "svědek smlouvy"},
}
MEMOIR_ENTITIES: dict[UUID, dict] = {
    KAREL: {"name": "Karel Havlíček", "description": "novinář", "birthYear": 1821, "deathYear": 1856},
    ANNA: {"name": "Anna Králová", "description": "stálá zákaznice"},
}

RESIDENTS: dict[UUID, tuple[str, str]] = {
    UUID(f"5e3a0000-0000-4000-8000-0000000e43{i:02d}"): resident for i, resident in enumerate((
        ("Josef Novotný", "pekař"), ("Josef Nováček", "švec"), ("Josefa Nová", "švadlena"), ("Václav Adámek", "kovář"),
        ("František Bílek", "mlynář"), ("Antonín Černý", "řezník"), ("Alois Dvořák", "učitel"), ("Rudolf Fiala", "krejčí"),
        ("Eduard Hájek", "truhlář"), ("Terezie Horáková", "porodní bába"), ("Matěj Jelínek", "hostinský"),
        ("Vojtěch Kolář", "bednář"), ("Kateřina Králová", "vdova"), ("Tomáš Kučera", "sedlák"), ("Ludvík Malý", "poštmistr"),
        ("Barbora Marková", "hokynářka"), ("Ignác Němec", "hrobník"), ("Štěpán Pokorný", "kostelník"),
        ("Jakub Procházka", "forman"), ("Magdalena Růžičková", "služka"), ("Prokop Sedláček", "zedník"),
        ("Hynek Svoboda", "starosta"), ("Ondřej Urban", "hajný"), ("Vilém Zeman", "lékárník")), start=1)}
"""Name and occupation of the people listed in ``TOWN_BOOK``."""

SECRET, MEMOIR, TOWN_BOOK = (UUID(f"5e3a0000-0000-4000-8000-0000000e42{i:02d}") for i in range(1, 4))
ACCOUNT_LINES = 45
"""Lines of the memoir's account, each with one mention of ``ANNA``."""

DOCUMENTS: dict[UUID, dict] = {
    SECRET: {"title": "Důvěrná smlouva", "yearIssued": 1860, "language": "ces", "documentType": "BOOK", "public": False},
    MEMOIR: {"title": "Paměti kupce", "author": ["Josef Kupec"], "yearIssued": 1878, "language": "ces",
             "documentType": "BOOK", "public": True},
    TOWN_BOOK: {"title": "Pamětní kniha města", "yearIssued": 1885, "language": "ces", "documentType": "BOOK",
                "public": True},
}
TEXTS: dict[UUID, tuple[str, ...]] = {
    SECRET: ("Smlouvu podepsali Jan Novák a svědek Petr Skrytý.",),
    MEMOIR: (
        "Dne 4. května přišel do krámu Jan\nNovák, lékař ze Lhoty, a s ním Karel Hav",
        "líček z Prahy. Jan Novák vyprávěl o cestě do Brna.\n",
        "Účet za rok 1877.\n" + "".join(f"Položka {i}: Anna Králová zaplatila {i} zl.\n" for i in range(1, ACCOUNT_LINES + 1)),
    ),
    TOWN_BOOK: (
        "Seznam obyvatel: Karel Havlíček, novinář; Anna Králová, kupcová; "
        + "; ".join(f"{name}, {occupation}" for name, occupation in RESIDENTS.values()) + ".\n",
        "Škola byla vystavěna z darů občanů a otevřena na podzim.\n",
        "Na jaře přišla velká povodeň. Voda strhla most a zaplavila dolní náměstí.\n",
    ),
}


def chunk_id(document: UUID, order: int) -> UUID:
    return uuid5(NAMESPACE, f"{document}:{order}")


def mention_object(uuid: UUID, document: UUID, chunks: Sequence[tuple[UUID, str]], anchor: int, needle: str, *,
                   entity: UUID | None, year: int | None, public: bool | None = True, entity_type: str = "person",
                   occurrence: int = 0, **extra) -> DataObject:
    """The mention of the ``occurrence``-th ``needle`` from the start of ``chunks[anchor]``
    (``chunks``: all of the document's chunks), with the context and positions the annotations'
    derivation gives that span."""
    source = [AnnotationChunk(id=i, document_id=document, order=order, text=text, start_char=p.start_char,
                              start_word=p.start_word, word_open_at_start=p.word_open_at_start)
              for order, ((i, text), p) in enumerate(zip(chunks, chunk_positions(t for _, t in chunks)))]
    local, index = "".join(text for _, text in chunks[anchor:]), -1
    for _ in range(occurrence + 1):
        index = local.index(needle, index + 1)
    assert index < len(chunks[anchor][1]), "a mention starts in its anchor chunk"
    start, end = utf16_offset(local, index), utf16_offset(local, index + len(needle))
    derived = derive(SpanSource(source, anchor, at_document_start=True, at_document_end=True), start, end)
    return DataObject(uuid=uuid, properties={
        **({"entityId": entity} if entity else {}), "entityType": entity_type,
        "documentId": document, "chunkId": chunks[anchor][0], "start": start, "end": end, "text": derived.text,
        "leftContext": derived.left_context, "rightContext": derived.right_context,
        "documentStartChar": derived.start_char, "documentEndChar": derived.end_char,
        "documentStartWord": derived.start_word, "documentEndWord": derived.end_word,
        **({"documentPublic": public} if public is not None else {}),
        **({"yearIssued": year} if year is not None else {}),
        "source": "test", "runId": "test-run", **extra})


def _documents(memoir: bool) -> list[UUID]:
    return [SECRET, MEMOIR, TOWN_BOOK] if memoir else [SECRET]


def _entities(memoir: bool) -> dict[UUID, dict]:
    if not memoir:
        return ENTITIES
    return ENTITIES | MEMOIR_ENTITIES | {i: {"name": name, "description": f"{occupation}, uveden v seznamu obyvatel"}
                                         for i, (name, occupation) in RESIDENTS.items()}


def _mentions(corpus: Corpus, memoir: bool) -> list[DataObject]:
    chunks = {UUID(d["id"]): [(UUID(c["id"]), c["text"]) for c in d["chunks"]] for d in corpus.documents.values()}
    chunks |= {d: [(chunk_id(d, i), text) for i, text in enumerate(TEXTS[d])] for d in _documents(memoir)}
    properties = {UUID(d["id"]): d["properties"] for d in corpus.documents.values()} | DOCUMENTS
    chronicle, letters = (UUID(corpus.documents[key]["id"]) for key in ("chronicle", "letters"))
    zdenku = chunks[letters][1][1].split()[1]  # as the corpus spells it (decomposed)
    places = [
        (chronicle, 0, "Jan Novák", 0, NOVAK), (chronicle, 1, "Jan Novák", 0, NOVAK), (SECRET, 0, "Jan Novák", 0, NOVAK),
        (SECRET, 0, "Petr Skrytý", 0, HIDDEN), (letters, 0, "Marie", 0, MARIE), (letters, 1, zdenku, 0, ZDENKA),
        (letters, 1, "Karel", 0, None),
    ]
    if memoir:
        places += [(MEMOIR, 0, "Jan\nNovák", 0, NAMESAKE), (MEMOIR, 0, "Karel Havlíček", 0, KAREL),
                   (MEMOIR, 1, "Jan Novák", 0, NAMESAKE),
                   *((MEMOIR, 2, "Anna Králová", i, ANNA) for i in range(ACCOUNT_LINES)),
                   (TOWN_BOOK, 0, "Karel Havlíček", 0, KAREL), (TOWN_BOOK, 0, "Anna Králová", 0, ANNA),
                   *((TOWN_BOOK, 0, name, 0, i) for i, (name, _) in RESIDENTS.items())]
    return [mention_object(uuid5(NAMESPACE, f"{document}:{anchor}:{needle}:{occurrence}"), document, chunks[document],
                           anchor, needle, occurrence=occurrence, entity=entity,
                           year=properties[document].get("yearIssued"), public=properties[document]["public"])
            for document, anchor, needle, occurrence, entity in places]


def _chunks(names: CollectionNames, document: UUID) -> list[DataObject]:
    objects = []
    for order, (text, position) in enumerate(zip(TEXTS[document], chunk_positions(TEXTS[document]))):
        objects.append(DataObject(
            uuid=chunk_id(document, order), references={"document": document},
            vector={"default": fake_embedding(text), SECOND_VECTOR: second_embedding(text)},
            properties={
                "text": text, "order": order, "language": "ces", "from_page": 1, "to_page": 1,
                "start_page_id": str(uuid5(NAMESPACE, f"{document}:page")), "end_paragraph": True,
                "startChar": position.start_char, "startWord": position.start_word,
                "wordOpenAtStart": position.word_open_at_start, "wordCount": word_count(position, text),
                "yearIssued": DOCUMENTS[document]["yearIssued"], "documentPublic": DOCUMENTS[document]["public"],
                "haveVector": ["default", SECOND_VECTOR]}))
    return objects


def seeded_ids(corpus: Corpus, *, memoir: bool) -> dict[str, set[str]]:
    """The ids ``seed_entities`` adds, by kind: documents, chunks, entities, mentions."""
    documents = _documents(memoir)
    return {
        "documents": {str(d) for d in documents},
        "chunks": {str(chunk_id(d, i)) for d in documents for i in range(len(TEXTS[d]))},
        "entities": {str(e) for e in _entities(memoir)},
        "mentions": {str(m.uuid) for m in _mentions(corpus, memoir)},
    }


async def seed_entities(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus, *, memoir: bool) -> None:
    """Add the identities, their documents and mentions to a store that holds the corpus, and build
    the identity lists (``entityIds``) from the mentions as an import does. The caller has verified
    that it owns the store."""
    from semant_demo.maintenance import entity_ids

    documents = _documents(memoir)
    mentions = _mentions(corpus, memoir)
    entities = _entities(memoir)
    for collection, objects in (
            (names.document_collection_name, [DataObject(uuid=d, properties=DOCUMENTS[d]) for d in documents]),
            (names.chunks_collection_name, [c for d in documents for c in _chunks(names, d)]),
            (names.entity_collection_name, [
                DataObject(uuid=i, properties={"type": "person", **p, "peoplegatorId": f"synthetic-{i.hex[-4:]}",
                                               "source": "test", "runId": "test-run"}) for i, p in entities.items()]),
            (names.mention_collection_name, mentions)):
        result = await client.collections.get(collection).data.insert_many(objects)
        if result.has_errors:
            raise RuntimeError(f"Seeding {collection} failed: {result.errors}")
    mentioned = [UUID(str(m.properties["documentId"])) for m in mentions]
    outcomes = await entity_ids.rebuild(client, await entity_ids.open_stores(client, names), mentioned, write=True)
    if failed := [o for o in outcomes if not o.complete]:
        raise RuntimeError(f"Building the identity lists failed: {failed}")
