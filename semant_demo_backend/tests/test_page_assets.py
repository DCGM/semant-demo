"""Page assets (#541): the filesystem store, the page reads and their HTTP contract.

The store derives every path from UUIDs and never serves a file outside its root. The
reads follow the document access rule (#279): a public document's pages are readable by
anyone; a restricted or unknown one's only through a collection the user can read that holds
it, with signed asset URLs checked again on every asset read. Every read checks the document
before touching any file and gives a text-only document (no manifest) an explicit
``available: false``.
"""
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from semant_demo.adapters.filesystem.page_assets import (
    ASSET_KINDS, InvalidManifest, ManifestPage, PageAssetStore, PageManifest, file_revision)
from semant_demo.adapters.weaviate.documents import chunk_properties
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.documents import pages
from semant_demo.features.documents.asset_access import AssetGrant, AssetSigner
from semant_demo.features.documents.schemas import DocumentChunk, LayoutStart
from semant_demo.main import create_app
from semant_demo.routes.dependencies import get_documents, get_user_collections
from semant_demo.users.auth import current_active_optional_user
from tests.app_support import make_test_config, offline_weaviate

DOC = UUID("5e3a0000-0000-4000-8000-00000000d541")
TEXT_ONLY = UUID("5e3a0000-0000-4000-8000-00000000d542")
RESTRICTED = UUID("5e3a0000-0000-4000-8000-00000000d543")
"""A document with ``public`` false (or no value), in ``COLLECTION``."""
COLLECTION = UUID("5e3a0000-0000-4000-8000-0000000c0279")
OWNER, SHARED, OTHER = (UUID(f"5e3a0000-0000-4000-8000-00000000a{i:03d}") for i in range(3))
PAGE_1, PAGE_2, PAGE_3 = (UUID(f"5e3a0000-0000-4000-8000-0000000d2f0{i}") for i in (1, 2, 3))
JPEG = b"\xff\xd8\xff\xe0 synthetic jpeg \xff\xd9"
LAYOUT = {"schema": "semant.page-layout", "version": 1, "pageId": str(PAGE_1), "regions": []}
ANCHOR = {"pageId": str(PAGE_2), "lineId": "r001-l002", "offset": 3, "match": "exact"}


def _manifest(document_id=DOC) -> PageManifest:
    return PageManifest(documentId=document_id, library="nlk",
                        params={"lineConfidence": 0.6, "minChunkChars": 768, "maxChunkChars": 1152},
                        pages=[ManifestPage(pageId=PAGE_1, order=0, label="[1]", pageType="FrontCover",
                                            width=1378, height=2000, image=True, layout=True, thumbnail=True),
                               ManifestPage(pageId=PAGE_2, order=1, label="2", pageType="NormalPage", layout=True),
                               ManifestPage(pageId=PAGE_3, order=2, label="3", pageType="Blank")])


@pytest.fixture
def store(tmp_path) -> PageAssetStore:
    store = PageAssetStore(tmp_path / "assets")
    store.write_manifest(_manifest())
    store.write_asset(DOC, PAGE_1, "image", JPEG)
    store.write_asset(DOC, PAGE_1, "thumbnail", JPEG[:8])
    store.write_asset(DOC, PAGE_1, "layout", json.dumps(LAYOUT).encode())
    store.write_asset(DOC, PAGE_2, "layout", json.dumps({**LAYOUT, "pageId": str(PAGE_2)}).encode())
    store.write_manifest(_manifest(RESTRICTED))
    store.write_asset(RESTRICTED, PAGE_1, "image", JPEG)
    return store


# --- store -------------------------------------------------------------------------------

def test_paths_are_derived_from_ids_only(tmp_path):
    store = PageAssetStore(tmp_path)

    assert store.manifest_path(DOC) == tmp_path / "5e" / str(DOC) / "manifest.json"
    assert store.asset_path(DOC, PAGE_1, "image") == tmp_path / "5e" / str(DOC) / f"{PAGE_1}.jpg"
    assert store.asset_path(DOC, PAGE_1, "layout").name == f"{PAGE_1}.json"
    assert store.asset_path(DOC, PAGE_1, "thumbnail").name == f"{PAGE_1}.thumb.jpg"
    with pytest.raises(ValueError):
        store.asset_path(DOC, "../../etc/passwd", "image")  # type: ignore[arg-type]


def test_manifest_and_assets_round_trip(store):
    assert store.read_manifest(DOC) == _manifest()
    assert store.asset_file(DOC, PAGE_1, "image").read_bytes() == JPEG
    assert store.asset_file(DOC, PAGE_3, "image") is None
    assert store.read_manifest(TEXT_ONLY) is None
    # The manifest file uses the documented key "schema".
    assert json.loads(store.manifest_path(DOC).read_text())["schema"] == "semant.page-manifest"
    assert [p.name for p in store.document_dir(DOC).iterdir() if p.name.endswith(".tmp")] == []


def test_a_store_without_root_has_no_pages():
    store = PageAssetStore(None)

    assert not store.enabled
    assert store.read_manifest(DOC) is None
    assert store.asset_file(DOC, PAGE_1, "image") is None


def test_files_reached_through_a_link_out_of_the_root_are_absent(store, tmp_path):
    outside = tmp_path / "secret.jpg"
    outside.write_bytes(b"secret")
    store.asset_path(DOC, PAGE_3, "image").symlink_to(outside)
    os.mkdir(store.asset_path(DOC, PAGE_2, "image"))  # a directory, not a file

    assert store.asset_file(DOC, PAGE_3, "image") is None
    assert store.asset_file(DOC, PAGE_2, "image") is None


@pytest.mark.parametrize("content", [
    b"not json",
    json.dumps({"schema": "semant.page-manifest", "version": 2, "documentId": str(DOC), "pages": []}).encode(),
    json.dumps({"schema": "semant.page-manifest", "version": 1, "documentId": str(DOC),
                "pages": [{"pageId": str(PAGE_1), "order": 0}, {"pageId": str(PAGE_1), "order": 1}]}).encode(),
    json.dumps({"schema": "semant.page-manifest", "version": 1, "documentId": str(DOC),
                "pages": [{"pageId": str(PAGE_1), "order": 1}]}).encode(),
    json.dumps({"schema": "semant.page-manifest", "version": 1, "documentId": str(TEXT_ONLY), "pages": []}).encode(),
])
def test_invalid_manifests_are_refused(store, content):
    store.manifest_path(DOC).write_bytes(content)

    with pytest.raises(InvalidManifest):
        store.read_manifest(DOC)


# --- service -----------------------------------------------------------------------------

class FakeDocuments:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.calls: list[tuple] = []

    async def is_public(self, document_id):
        self.calls.append(("is_public", document_id))
        return document_id in (DOC, TEXT_ONLY)

    async def read_chunks_covering_page(self, document_id, page, limit):
        self.calls.append(("page", document_id, page, limit))
        return [c for c in self.chunks if c.from_page <= page <= c.to_page][:limit]


class FakeCollections:
    """``COLLECTION`` of ``OWNER``, shared with ``SHARED``, holding ``RESTRICTED``."""

    def __init__(self):
        self.shared = {SHARED}
        self.documents = {RESTRICTED}

    async def read_access_record(self, cid):
        return (OWNER, set(self.shared)) if cid == COLLECTION else None

    async def document_in_collection(self, document_id, cid):
        return cid == COLLECTION and document_id in self.documents


class User:
    def __init__(self, user_id):
        self.id, self.is_superuser = user_id, False


class RecordingStore(PageAssetStore):
    def __init__(self, inner: PageAssetStore):
        super().__init__(inner.root)
        self.touched = False

    def read_manifest(self, document_id):
        self.touched = True
        return super().read_manifest(document_id)

    def asset_file(self, document_id, page_id, kind):
        self.touched = True
        return super().asset_file(document_id, page_id, kind)

    def asset_revisions(self, document_id):
        self.touched = True
        return super().asset_revisions(document_id)


def _chunk(order, from_page, to_page, anchor=None) -> DocumentChunk:
    return DocumentChunk(id=uuid4(), text=f"chunk {order}", start_page_id=PAGE_1, from_page=from_page,
                         to_page=to_page, document=DOC, order=order, layoutStart=anchor)


async def test_manifest_lists_every_page_with_urls_of_available_assets(store):
    result = await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, str(DOC))

    assert result.available
    first, second, blank = result.pages
    assert (first.order, first.label, first.page_type, first.width, first.height) == (0, "[1]", "FrontCover", 1378, 2000)
    assert first.image_url == f"/api/documents/{DOC}/pages/{PAGE_1}/image?v={_rev(store, PAGE_1, 'image')}"
    assert first.thumbnail_url == f"/api/documents/{DOC}/pages/{PAGE_1}/thumbnail?v={_rev(store, PAGE_1, 'thumbnail')}"
    assert (second.image_url, second.layout_url) == (
        None, f"/api/documents/{DOC}/pages/{PAGE_2}/layout?v={_rev(store, PAGE_2, 'layout')}")
    assert (blank.page_id, blank.image_url, blank.layout_url, blank.thumbnail_url) == (PAGE_3, None, None, None)


def _rev(store, page_id, kind, document_id=DOC) -> str:
    revision = store.asset_revisions(document_id).get((page_id, kind))
    assert revision
    return revision


def _replace_later(store, page_id, kind, data, document_id=DOC) -> None:
    """Re-imports one asset with a modification time surely after the current one's (a fast
    filesystem may give two writes in a row the same time)."""
    before = store.asset_file(document_id, page_id, kind).stat().st_mtime_ns
    store.write_asset(document_id, page_id, kind, data)
    path = store.asset_path(document_id, page_id, kind)
    os.utime(path, ns=(before + 1_000_000_000, before + 1_000_000_000))


async def test_a_reimported_asset_gets_a_new_url_and_unchanged_ones_keep_theirs(store):
    """#595: a browser that cached the old scan under a stable URL would pair it with the new
    layout; the manifest read after the import names the replaced files by new URLs."""
    before = (await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, DOC)).pages[0]
    again = (await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, DOC)).pages[0]
    _replace_later(store, PAGE_1, "image", JPEG + b"\x00")
    _replace_later(store, PAGE_1, "layout", json.dumps({**LAYOUT, "regions": [{}]}).encode())
    after = (await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, DOC)).pages[0]

    assert again == before  # unchanged assets keep their URLs, and the caches' copies
    assert after.image_url != before.image_url and after.layout_url != before.layout_url
    assert after.thumbnail_url == before.thumbnail_url
    assert after.image_url.split("?")[0] == before.image_url.split("?")[0]  # the same route


def test_revisions_follow_the_files_of_the_store_rule(store, tmp_path):
    """One directory scan gives each asset the revision of its file (as the ETag does), and
    leaves out what ``asset_file`` treats as absent."""
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(JPEG)
    folder = store.document_dir(DOC)
    os.symlink(outside, store.asset_path(DOC, PAGE_2, "image"))                 # a link out of the root
    os.symlink(store.asset_path(DOC, PAGE_1, "image"), store.asset_path(DOC, PAGE_3, "image"))  # inside it
    (folder / f"{PAGE_2}.thumb.jpg").mkdir()                                     # not a file
    (folder / "notes.jpg").write_bytes(b"x")                                     # not an asset name

    revisions = store.asset_revisions(DOC)

    expected = {(page, kind): file_revision(path.stat()) for page in (PAGE_1, PAGE_2, PAGE_3) for kind in ASSET_KINDS
                if (path := store.asset_file(DOC, page, kind)) is not None}
    assert revisions == expected
    assert set(revisions) == {(PAGE_1, "image"), (PAGE_1, "thumbnail"), (PAGE_1, "layout"), (PAGE_2, "layout"),
                              (PAGE_3, "image")}
    assert store.asset_revisions(uuid4()) == {} and PageAssetStore(None).asset_revisions(DOC) == {}


async def test_a_large_manifest_is_read_with_one_scan_not_a_lookup_per_file(tmp_path, monkeypatch):
    """#595 review: resolving and statting each of a 528-page document's 1,584 files on every
    manifest read made it ~50 times slower. The paths resolved stay a handful."""
    store = PageAssetStore(tmp_path / "assets")
    page_ids = [uuid4() for _ in range(528)]
    for page_id in page_ids:
        for kind in ASSET_KINDS:
            store.write_asset(DOC, page_id, kind, b"x")
    store.write_manifest(PageManifest(documentId=DOC, pages=[
        ManifestPage(pageId=p, order=i, image=True, layout=True, thumbnail=True) for i, p in enumerate(page_ids)]))
    resolved = []
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, *a, **k: resolved.append(self) or real_resolve(self, *a, **k))

    result = await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, DOC)

    assert all("?v=" in (p.image_url or "") + (p.layout_url or "") for p in result.pages)
    assert len(result.pages) == 528 and len(resolved) < 10


async def test_a_text_only_document_has_no_pages(store):
    result = await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, TEXT_ONLY)

    assert (result.available, result.pages) == (False, [])


async def test_an_unreadable_manifest_falls_back_to_text_only(store, caplog):
    store.manifest_path(DOC).write_text("{")

    result = await pages.read_pages(FakeDocuments(), FakeCollections(), store, None, DOC)

    assert (result.available, result.pages) == (False, [])
    assert "Unreadable page manifest" in caplog.text


@pytest.mark.parametrize("document_id", [str(uuid4()), "not-a-uuid", "../5e", str(RESTRICTED)])
async def test_unknown_documents_touch_no_files(store, document_id):
    recording = RecordingStore(store)

    for read in (pages.read_pages(FakeDocuments(), FakeCollections(), recording, None, document_id),
                 pages.read_page_asset(FakeDocuments(), FakeCollections(), recording, document_id, PAGE_1, "image")):
        with pytest.raises(NotFoundError):
            await read
    assert not recording.touched


@pytest.mark.parametrize("page_id, kind", [(PAGE_2, "image"), (PAGE_3, "layout"), ("not-a-uuid", "image"),
                                           (uuid4(), "thumbnail")])
async def test_absent_assets_are_not_found(store, page_id, kind):
    with pytest.raises(NotFoundError):
        await pages.read_page_asset(FakeDocuments(), FakeCollections(), store, DOC, page_id, kind)


async def test_page_chunks_are_the_chunks_covering_the_page_and_bounded():
    chunks = [_chunk(0, 0, 1), _chunk(1, 1, 1, LayoutStart(**ANCHOR)), _chunk(2, 1, 3), _chunk(3, 3, 3)]
    documents = FakeDocuments(chunks)

    result = await pages.read_page_chunks(documents, FakeCollections(), None, DOC, 1, 2)

    assert [c.order for c in result.chunks] == [0, 1]
    assert result.has_more and result.page == 1
    assert result.chunks[1].layoutStart == LayoutStart(**ANCHOR)
    assert documents.calls[-1] == ("page", DOC, 1, 3)
    assert (await pages.read_page_chunks(documents, FakeCollections(), None, DOC, 2, 5)).chunks == [chunks[2]]
    for page, limit in ((-1, 5), (0, 0), (0, pages.MAX_PAGE_CHUNKS + 1)):
        with pytest.raises(InvalidRequestError):
            await pages.read_page_chunks(documents, FakeCollections(), None, DOC, page, limit)


def test_stored_anchors_are_parsed_and_invalid_ones_left_out(caplog):
    assert chunk_properties({"order": 1})["order"] == 1
    assert chunk_properties({"layoutStart": {**ANCHOR, "offset": 3.0}})["layoutStart"] == LayoutStart(**ANCHOR)
    assert chunk_properties({"layoutStart": {**ANCHOR, "match": "fuzzy"}})["layoutStart"] is None
    assert chunk_properties({"layoutStart": {"pageId": None, "lineId": None, "offset": None, "match": None}}
                            )["layoutStart"] is None
    assert "invalid stored chunk layoutStart" in caplog.text


# --- HTTP --------------------------------------------------------------------------------

@pytest.fixture
def collections():
    return FakeCollections()


@pytest.fixture
def signed_in():
    """The signed-in user of ``client``'s requests (``user`` = None: anonymous)."""
    return {"user": None}


@pytest.fixture
async def client(tmp_path, store, collections, signed_in):
    app = create_app(make_test_config(tmp_path, PAGE_ASSETS_DIR=str(store.root)), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = lambda: FakeDocuments([_chunk(0, 0, 1, LayoutStart(**ANCHOR))])
    app.dependency_overrides[get_user_collections] = lambda: collections
    app.dependency_overrides[current_active_optional_user] = lambda: signed_in["user"]
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def test_assets_are_served_anonymously_with_type_and_caching(client):
    image = await client.get(f"/api/documents/{DOC}/pages/{PAGE_1}/image")
    layout = await client.get(f"/api/documents/{DOC}/pages/{PAGE_1}/layout")
    thumbnail = await client.get(f"/api/documents/{DOC}/pages/{PAGE_1}/thumbnail")

    assert (image.status_code, image.headers["content-type"], image.content) == (200, "image/jpeg", JPEG)
    # Revalidated on every use, so a document that stops being public is not served from a cache.
    assert image.headers["cache-control"] == "public, no-cache"
    assert (layout.status_code, layout.headers["content-type"], layout.json()) == (200, "application/json", LAYOUT)
    assert layout.headers["cache-control"] == "public, no-cache"
    assert (thumbnail.status_code, thumbnail.headers["content-type"]) == (200, "image/jpeg")


async def test_assets_answer_conditional_requests(client, store):
    path = f"/api/documents/{DOC}/pages/{PAGE_1}/layout"
    first = await client.get(path)

    again = await client.get(path, headers={"If-None-Match": first.headers["etag"]})
    store.write_asset(DOC, PAGE_1, "layout", b'{"replaced": true}')
    changed = await client.get(path, headers={"If-None-Match": first.headers["etag"]})

    assert (again.status_code, again.content, again.headers["etag"]) == (304, b"", first.headers["etag"])
    assert (changed.status_code, changed.json()) == (200, {"replaced": True})


async def test_a_reimported_asset_is_fetched_at_its_new_url_and_an_unchanged_one_revalidated(client, store):
    """#595 over HTTP: the manifest's URL is the asset's ETag; after a re-import the manifest
    names the new file, and a request with the old ETag gets it, not a 304. The old manifest's
    URL is refused (410): its page belongs to the old file, never to the new one."""
    async def manifest_page():
        response = await client.get(f"/api/documents/{DOC}/pages")
        assert response.status_code == 200
        return response.json()["pages"][0]

    old = await manifest_page()
    image = await client.get(old["image_url"])
    thumbnail = await client.get(old["thumbnail_url"])
    assert image.headers["etag"] == '"' + old["image_url"].split("?v=")[1] + '"'
    _replace_later(store, PAGE_1, "image", JPEG + b"\x00")
    new = await manifest_page()
    unchanged = await client.get(new["thumbnail_url"], headers={"If-None-Match": thumbnail.headers["etag"]})
    fresh = await client.get(new["image_url"], headers={"If-None-Match": image.headers["etag"]})
    stale_url = await client.get(old["image_url"], headers={"If-None-Match": image.headers["etag"]})

    assert new["image_url"] != old["image_url"] and new["thumbnail_url"] == old["thumbnail_url"]
    assert (unchanged.status_code, unchanged.headers["etag"]) == (304, thumbnail.headers["etag"])
    assert (fresh.status_code, fresh.content) == (200, JPEG + b"\x00")
    assert fresh.headers["etag"] == '"' + new["image_url"].split("?v=")[1] + '"'
    assert fresh.headers["cache-control"] == "public, no-cache"
    assert (stale_url.status_code, stale_url.headers["cache-control"]) == (410, "no-store")
    assert "etag" not in stale_url.headers and JPEG not in stale_url.content
    # Without a revision the current file is served, as before #595.
    plain = await client.get(old["image_url"].split("?")[0])
    assert (plain.status_code, plain.content) == (200, JPEG + b"\x00")


@pytest.mark.parametrize("header", ['W/"{etag}"', '"other", W/"{etag}"', "*"])
async def test_weak_etags_and_any_answer_not_modified(client, header):
    """A proxy that compresses the layout file (nginx gzip) weakens its ETag; the browser then
    revalidates with ``W/"..."``, which matches by the weak comparison (RFC 9110)."""
    path = f"/api/documents/{DOC}/pages/{PAGE_1}/layout"
    etag = (await client.get(path)).headers["etag"]

    again = await client.get(path, headers={"If-None-Match": header.format(etag=etag.strip('"'))})
    other = await client.get(path, headers={"If-None-Match": 'W/"other"'})

    assert (again.status_code, again.content, again.headers["etag"]) == (304, b"", etag)
    assert other.status_code == 200


@pytest.mark.parametrize("path", [
    f"/api/documents/{DOC}/pages/{PAGE_2}/image",              # page without a scan
    f"/api/documents/{uuid4()}/pages/{PAGE_1}/image",          # unknown document
    f"/api/documents/not-a-uuid/pages/{PAGE_1}/image",
    f"/api/documents/{DOC}/pages/..%2F..%2Fmanifest/image",
    f"/api/documents/{DOC}/pages/manifest/layout",
])
async def test_absent_or_malformed_assets_are_404(client, path):
    assert (await client.get(path)).status_code == 404


async def test_unknown_asset_kinds_are_rejected(client):
    assert (await client.get(f"/api/documents/{DOC}/pages/{PAGE_1}/manifest.json")).status_code == 422


async def test_page_manifest_and_page_chunks_over_http(client):
    manifest = await client.get(f"/api/documents/{DOC}/pages")
    text_only = await client.get(f"/api/documents/{TEXT_ONLY}/pages")
    unknown = await client.get(f"/api/documents/{uuid4()}/pages")
    chunks = await client.get(f"/api/documents/{DOC}/chunks/by_page", params={"page": 1})
    too_many = await client.get(f"/api/documents/{DOC}/chunks/by_page", params={"page": 1, "limit": 51})

    assert manifest.status_code == 200, manifest.text
    assert manifest.headers["cache-control"] == "no-cache"
    body = manifest.json()
    assert body["available"] and [p["order"] for p in body["pages"]] == [0, 1, 2]
    assert body["pages"][2] == {"page_id": str(PAGE_3), "order": 2, "label": "3", "page_type": "Blank"}
    assert text_only.json() == {"document_id": str(TEXT_ONLY), "available": False, "pages": []}
    assert unknown.status_code == 404
    assert chunks.status_code == 200, chunks.text
    assert chunks.json()["chunks"][0]["layoutStart"] == ANCHOR
    assert (chunks.json()["page"], chunks.json()["has_more"]) == (1, False)
    assert too_many.status_code == 422


async def test_without_an_asset_directory_every_document_is_text_only(tmp_path):
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = FakeDocuments
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        manifest = await client.get(f"/api/documents/{DOC}/pages")
        image = await client.get(f"/api/documents/{DOC}/pages/{PAGE_1}/image")

    assert manifest.json() == {"document_id": str(DOC), "available": False, "pages": []}
    assert image.status_code == 404


def test_page_reads_need_no_login_and_take_a_collection(openapi_schema):
    """Assets are loaded by the browser without a token; the manifest and page chunks take an
    optional login and ``collection_id`` (#279), and are answered anonymously (tests above)."""
    paths = openapi_schema["paths"]

    assert "security" not in paths["/api/documents/{document_id}/pages/{page_id}/{kind}"]["get"]
    for path in ("/api/documents/{document_id}/pages", "/api/documents/{document_id}/chunks/by_page"):
        parameters = {p["name"]: p for p in paths[path]["get"]["parameters"]}
        assert not parameters["collection_id"]["required"]
    kind = next(p for p in paths["/api/documents/{document_id}/pages/{page_id}/{kind}"]["get"]["parameters"]
                if p["name"] == "kind")
    assert kind["schema"]["enum"] == ["image", "layout", "thumbnail"]


# --- restricted documents (#279) ----------------------------------------------------------

SECRET = "test-asset-secret"


def test_asset_tokens_name_one_document_and_expire():
    now = [1_000_000.0]
    signer = AssetSigner(SECRET, lifetime_seconds=60, clock=lambda: now[0])
    grant = AssetGrant(RESTRICTED, COLLECTION, OWNER)
    signed = signer.sign(grant)
    token = signed.token

    assert signer.verify(token, RESTRICTED) == grant
    assert signer.verify(token, DOC) is None                                  # another document
    assert AssetSigner("another secret").verify(token, RESTRICTED) is None   # another key
    tampered = token.replace(OWNER.hex, OTHER.hex)
    assert tampered != token and signer.verify(tampered, RESTRICTED) is None
    assert signer.verify(None, RESTRICTED) is None and signer.verify("x.y", RESTRICTED) is None
    assert signed.expires_at.timestamp() == 1_000_060
    now[0] += 61
    assert signer.verify(token, RESTRICTED) is None


def test_asset_tokens_expire_after_thirty_minutes():
    """Maintainer decision on #789: a signed URL is a bearer credential, valid 30 minutes."""
    now = [1_000_000.0]
    signer = AssetSigner(SECRET, clock=lambda: now[0])
    token = signer.sign(AssetGrant(RESTRICTED, COLLECTION, OWNER)).token

    now[0] += 30 * 60
    assert signer.verify(token, RESTRICTED) is not None
    now[0] += 1
    assert signer.verify(token, RESTRICTED) is None


@pytest.mark.parametrize("user", [None, OWNER, OTHER])
async def test_a_restricted_document_has_no_pages_without_its_collection(store, user):
    recording = RecordingStore(store)
    reader = User(user) if user else None

    for read in (pages.read_pages(FakeDocuments(), FakeCollections(), recording, reader, RESTRICTED),
                 pages.read_page_chunks(FakeDocuments(), FakeCollections(), reader, RESTRICTED, 0, 5),
                 pages.read_page_asset(FakeDocuments(), FakeCollections(), recording, RESTRICTED, PAGE_1, "image",
                                       None, AssetSigner(SECRET))):
        with pytest.raises(NotFoundError):
            await read
    assert not recording.touched


async def test_a_public_document_read_through_a_collection_keeps_plain_urls(store):
    collections = FakeCollections()
    collections.documents.add(DOC)

    result = await pages.read_pages(FakeDocuments(), collections, store, User(OWNER), DOC, COLLECTION,
                                    AssetSigner(SECRET))

    assert result.pages[0].image_url == f"/api/documents/{DOC}/pages/{PAGE_1}/image?v={_rev(store, PAGE_1, 'image')}"
    assert result.access_expires_at is None


async def _restricted_image_url(client, signed_in, user=OWNER) -> str:
    signed_in["user"] = User(user)
    manifest = await client.get(f"/api/documents/{RESTRICTED}/pages", params={"collection_id": str(COLLECTION)})
    assert manifest.status_code == 200, manifest.text
    assert manifest.headers["cache-control"] == "private, no-store"
    # The viewer reads the manifest again before its signed URLs expire.
    expires = datetime.fromisoformat(manifest.json()["access_expires_at"])
    assert timedelta(minutes=29) < expires - datetime.now(UTC) <= timedelta(minutes=30)
    signed_in["user"] = None  # the browser loads the image without a token
    return manifest.json()["pages"][0]["image_url"]


async def test_a_stale_revision_is_refused_only_after_the_access_checks(client, store, signed_in):
    """#595 review: a stale ``v`` says nothing about a document the caller may not read (404 as
    before); with valid access it is refused (410), never served the new file or a 304."""
    url = await _restricted_image_url(client, signed_in)
    current = await client.get(url)
    _replace_later(store, PAGE_1, "image", JPEG + b"\x00", RESTRICTED)

    stale = await client.get(url, headers={"If-None-Match": current.headers["etag"]})
    unsigned = await client.get(url.split("&access=")[0])

    assert (current.status_code, stale.status_code, unsigned.status_code) == (200, 410, 404)


@pytest.mark.parametrize("user", [OWNER, SHARED])
async def test_a_restricted_document_scan_is_served_through_its_collection_only(client, store, signed_in, user):
    plain = f"/api/documents/{RESTRICTED}/pages/{PAGE_1}/image"
    url = await _restricted_image_url(client, signed_in, user)

    image = await client.get(url)

    assert url.startswith(f"{plain}?v={_rev(store, PAGE_1, 'image', RESTRICTED)}&access=")
    assert (image.status_code, image.content) == (200, JPEG)
    assert image.headers["cache-control"] == "private, no-store"
    assert (await client.get(plain)).status_code == 404
    assert (await client.get(plain, params={"access": "forged"})).status_code == 404
    # The token names its document: it opens no other restricted document's assets.
    other = url.replace(str(RESTRICTED), str(uuid4()), 1)
    assert (await client.get(other)).status_code == 404


@pytest.mark.parametrize("user, status", [(None, 401), (OTHER, 404)])
async def test_a_restricted_manifest_needs_read_access_to_the_collection(client, signed_in, user, status):
    signed_in["user"] = User(user) if user else None

    response = await client.get(f"/api/documents/{RESTRICTED}/pages", params={"collection_id": str(COLLECTION)})
    unscoped = await client.get(f"/api/documents/{RESTRICTED}/pages")

    assert (response.status_code, unscoped.status_code) == (status, 404)


@pytest.mark.parametrize("change", ["unshare", "remove document"])
async def test_a_signed_url_stops_working_when_the_collection_route_is_revoked(client, signed_in, collections,
                                                                                change):
    url = await _restricted_image_url(client, signed_in, SHARED)
    assert (await client.get(url)).status_code == 200

    if change == "unshare":
        collections.shared.clear()
    else:
        collections.documents.clear()

    assert (await client.get(url)).status_code == 404
