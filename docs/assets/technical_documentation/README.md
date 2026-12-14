# Publishing the technical documentation

The authoritative body of the formal Quezio technical documentation is
[TECHNICAL_DOCUMENTATION.md](../../TECHNICAL_DOCUMENTATION.md), including the six PNG figures
in this directory. The Google Doc and submitted PDF are generated outputs, not independent
sources. Make body changes through GitHub PRs. The cover template in this directory holds
the official title page, project identification, Czech summary, headers, footers and page
styles. Edit it separately if those change. The template contains no copy of the body.

## Generate a local document

From the repository root, install the optional publishing dependencies into a dedicated
environment (these are not application dependencies):

```sh
python3 -m venv /tmp/quezio-doc-venv
/tmp/quezio-doc-venv/bin/pip install -r scripts/requirements-technical-documentation.txt
/tmp/quezio-doc-venv/bin/python scripts/publish_technical_documentation.py --output /tmp/quezio.docx
```

Open the DOCX to check the layout. It can also be uploaded manually to Google Drive and
opened as a Google Doc. No Google account, network or credentials are required for local
generation once dependencies are installed. The generator supports the document's current
Markdown subset: headings, paragraphs, bold/italic/code, HTTP(S) links, flat lists, tables,
fenced code and standalone local PNGs followed by a Figure N. caption. Unsupported elements
fail rather than being silently omitted.

## Publish as a native Google Doc

Enable Google Drive API in a Google Cloud project, configure the OAuth consent screen and
create a **Desktop app** OAuth client. Download the client JSON outside the repository.
The account used in the browser must have access to the destination. Never commit credentials.
A normal publish creates a new native document using the narrow drive.file scope:

```sh
/tmp/quezio-doc-venv/bin/python scripts/publish_technical_documentation.py \
  --output /tmp/quezio.docx --oauth-client ~/client_secret.json
```

Use `--folder-id FOLDER_ID` to create in an existing shared folder. For replacement of
an existing native Google Doc, use `--replace-id DOCUMENT_ID --confirm-replace`.
Both operations require the broader Drive scope; the script requests it only in these cases.
Replacement overwrites the entire document content, including manually edited front matter,
and may invalidate comments or suggestions. Prefer creating a new document and comparing it
before replacing the shared copy. Google import may change pagination and formatting; check
the imported document before PDF export. No automatic publication runs in CI.

## Regression test

```sh
/tmp/quezio-doc-venv/bin/python -m unittest discover -s scripts -p test_publish_technical_documentation.py
```
