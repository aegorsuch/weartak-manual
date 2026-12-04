#!/usr/bin/env python3
"""Export the WearTAK manual into a new private staging directory."""

import argparse
import concurrent.futures
import ctypes
import hashlib
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ORIGIN = "https://wiki.tak.gov"
ROOT = "454033873"
REPO = Path(__file__).resolve().parents[1]


def windows_token():
    if sys.platform != "win32":
        raise RuntimeError("Set CONFLUENCE_TOKEN in your environment.")
    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
        ]

    api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                              ctypes.POINTER(ctypes.POINTER(Credential))]
    api.CredFree.argtypes = [ctypes.c_void_p]
    credential = ctypes.POINTER(Credential)()
    if not api.CredReadW("tak-confluence-api", 1, 0, ctypes.byref(credential)):
        raise RuntimeError("Cannot read tak-confluence-api from Windows Credential Manager.")
    try:
        raw = ctypes.string_at(credential.contents.CredentialBlob,
                               credential.contents.CredentialBlobSize)
        return raw.decode("utf-16-le" if b"\0" in raw else "utf-8").rstrip("\0")
    finally:
        api.CredFree(credential)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Confluence:
    def __init__(self, token):
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirect())

    def fetch(self, url):
        url = urllib.parse.urljoin(ORIGIN, url)
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "wiki.tak.gov":
            raise ValueError("Refusing to send credentials outside wiki.tak.gov")
        request = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "*/*",
        })
        with self.opener.open(request, timeout=90) as response:
            return response.read()

    def json(self, url):
        return json.loads(self.fetch(url))

    def pages(self):
        pages = []

        def visit(page_id, parent):
            page = self.json("/rest/api/content/" + page_id + "?expand=body.view,version")
            pages.append({
                "id": page_id, "parent": parent, "title": page["title"],
                "body": page["body"]["view"]["value"], "version": page["version"]["number"],
                "source": urllib.parse.urljoin(ORIGIN, page["_links"]["webui"]),
            })
            start = 0
            while True:
                children = self.json(f"/rest/api/content/{page_id}/child/page?limit=100&start={start}")["results"]
                for child in children:
                    visit(child["id"], page_id)
                if len(children) < 100:
                    break
                start += len(children)

        visit(ROOT, None)
        return pages


def source_page(url):
    parts = urllib.parse.urlsplit(urllib.parse.urljoin(ORIGIN, url))
    if parts.netloc != "wiki.tak.gov":
        return None
    match = re.search(r"/pages/(\d+)(?:/|$)", parts.path)
    if match:
        return match.group(1)
    if parts.path.endswith("/viewpage.action"):
        return urllib.parse.parse_qs(parts.query).get("pageId", [None])[0]
    return None


def output_page(page_id, current):
    target = "index.html" if page_id == ROOT else "pages/" + page_id + ".html"
    return ("../" if current != ROOT else "") + target


def attachment_url(url):
    absolute = urllib.parse.urljoin(ORIGIN, url)
    parts = urllib.parse.urlsplit(absolute)
    if parts.scheme == "https" and parts.netloc == "wiki.tak.gov" and parts.path.startswith("/download/attachments/"):
        return absolute
    return None


def asset_name(url):
    path = urllib.parse.urlsplit(url).path
    extension = Path(urllib.parse.unquote(path)).suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", extension):
        extension = ".bin"
    return "assets/" + hashlib.sha256(url.encode()).hexdigest()[:24] + extension


VOID = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
DROP_CONTENT = {"script", "style", "iframe", "object", "embed", "form"}
ATTRS = {"id", "class", "title", "alt", "width", "height", "colspan", "rowspan", "scope", "start", "reversed", "name"}


class Converter(HTMLParser):
    def __init__(self, page, ids, recovered=None):
        super().__init__(convert_charrefs=True)
        self.page = page
        self.ids = ids
        self.out = []
        self.assets = set()
        self.gaps = []
        self.text = []
        self.dropped = 0
        self.recovered = recovered or {}
        self.recoveries = []

    def handle_starttag(self, tag, attrs):
        if tag in DROP_CONTENT:
            if tag not in VOID:
                self.dropped += 1
            self.gaps.append("Unsupported embedded content: " + tag)
            return
        if self.dropped:
            return
        attrs = dict(attrs)
        if tag == "img" and re.search(r"/images/icons/(?:emoticons/error\.svg|linkext7\.gif)(?:\?|$)", attrs.get("src", "")):
            if "error.svg" in attrs["src"]:
                self.out.append('<span aria-label="Error">[Error]</span>')
            return
        if tag == "img" and "unknown-attachment" in attrs.get("src", ""):
            name = attrs.get("title", "Unnamed attachment")
            if name in self.recovered:
                url = self.recovered[name]
                self.assets.add(url)
                self.recoveries.append(name)
                src = ("../" if self.page["id"] != ROOT else "") + asset_name(url)
                self.out.append('<img src="' + html.escape(src, quote=True) + '" alt="' +
                                html.escape("Recovered screenshot from " + self.page["title"], quote=True) +
                                '" loading="lazy">')
                return
            self.gaps.append(f"Missing source attachment: {name}")
            self.out.append('<span class="missing-image">[Missing source screenshot: ' + html.escape(name) + ']</span>')
            return
        clean = []
        for key, value in attrs.items():
            if value is None:
                continue
            if key in ATTRS:
                clean.append((key, value))
            elif key in ("href", "src"):
                asset = attachment_url(value)
                page_id = source_page(value)
                if asset:
                    self.assets.add(asset)
                    value = ("../" if self.page["id"] != ROOT else "") + asset_name(asset)
                elif page_id in self.ids:
                    fragment = urllib.parse.urlsplit(value).fragment
                    value = output_page(page_id, self.page["id"]) + ("#" + fragment if fragment else "")
                elif value.startswith("#"):
                    pass
                elif urllib.parse.urlsplit(urllib.parse.urljoin(ORIGIN, value)).scheme in ("https", "http", "mailto"):
                    value = urllib.parse.urljoin(ORIGIN, value)
                    if key == "src":
                        self.gaps.append("External or unsupported image: " + value)
                        continue
                    if page_id and page_id not in self.ids:
                        self.gaps.append("Confluence link outside mirrored hierarchy: " + value)
                else:
                    self.gaps.append("Unsupported link or image on " + tag)
                    continue
                clean.append((key, value))
        if tag == "img":
            if not any(k == "src" for k, _ in clean):
                self.out.append('<span class="missing-image">[Image unavailable]</span>')
                return
            if not any(k == "alt" for k, _ in clean):
                clean.append(("alt", attrs.get("title", "Screenshot from " + self.page["title"])))
            clean.append(("loading", "lazy"))
        rendered = "".join(' ' + k + '="' + html.escape(v, quote=True) + '"' for k, v in clean)
        self.out.append("<" + tag + rendered + ">")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in DROP_CONTENT:
            if self.dropped:
                self.dropped -= 1
            return
        if not self.dropped and tag not in VOID:
            self.out.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.dropped:
            self.out.append(html.escape(data))
            self.text.append(data)


def navigation(pages, current):
    children = {}
    parents = {}
    for page in pages:
        children.setdefault(page["parent"], []).append(page)
        parents[page["id"]] = page["parent"]

    ancestors = set()
    parent = parents.get(current)
    while parent is not None:
        ancestors.add(parent)
        parent = parents.get(parent)

    def tree(parent):
        if parent not in children:
            return ""
        result = ['<ul>']
        for page in children[parent]:
            active = ' aria-current="page"' if page["id"] == current else ""
            title = html.escape(page["title"])
            result.append('<li><a href="' + output_page(page["id"], current) + '"' + active + '>' + title + '</a>')
            if page["id"] in children:
                opened = " open" if page["id"] == ROOT or page["id"] in ancestors else ""
                result.append('<details' + opened + '><summary aria-label="Subpages of ' +
                              html.escape(page["title"], quote=True) + '">Subpages (' +
                              str(len(children[page["id"]])) + ')</summary>' + tree(page["id"]) + '</details>')
            result.append('</li>')
        return "".join(result) + "</ul>"

    return tree(None)


def recover_attachments(client, pages):
    names = set()
    for page in pages:
        for tag in re.findall(r'<img\b[^>]*unknown-attachment[^>]*>', page["body"], re.I):
            match = re.search(r'\btitle="(worddav([a-f0-9]{32})\.[a-z0-9]+)"', tag, re.I)
            if match:
                names.add(html.unescape(match.group(1)))
    if not names:
        return {}, {}
    candidates = {}
    for page in pages:
        start = 0
        while True:
            attachments = client.json(f"/rest/api/content/{page['id']}/child/attachment?limit=100&start={start}")["results"]
            for attachment in attachments:
                if attachment["title"] in names:
                    candidates.setdefault(attachment["title"], []).append(
                        urllib.parse.urljoin(ORIGIN, attachment["_links"]["download"]))
            if len(attachments) < 100:
                break
            start += len(attachments)
    recovered, cache = {}, {}
    for name, urls in candidates.items():
        expected = name[7:39].lower()
        for url in urls:
            data = client.fetch(url)
            if hashlib.md5(data).hexdigest() == expected:
                recovered[name] = url
                cache[url] = data
                break
    return recovered, cache


def page_html(page, pages, body):
    prefix = "../" if page["id"] != ROOT else ""
    title = html.escape(page["title"])
    source = html.escape(page["source"], quote=True)
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | WearTAK Manual</title><link rel="stylesheet" href="{prefix}style.css"></head>
<body data-base="{prefix}"><a class="skip" href="#content">Skip to content</a>
<header class="topbar"><a class="brand" href="{output_page(ROOT, page["id"])}">WearTAK <span>Manual</span></a><span class="topbar-note">Public documentation</span></header>
<div class="notice"><strong>Review in progress.</strong> Imported workflows and screenshots may be outdated or describe features moved to plugins. DESIGNING and TEAMING are historical labels and need verification.</div>
<div class="layout"><aside class="sidebar"><div class="sidebar-inner"><label for="search">Search the manual</label>
<input id="search" type="search" placeholder="Search pages and content" autocomplete="off">
<div id="search-results" class="search-results" aria-live="polite"></div><nav aria-label="Manual pages">{navigation(pages, page["id"])}</nav></div></aside>
<main id="content"><div class="page-meta"><a href="{source}">Confluence source</a><span>Version {page["version"]}</span></div>
<h1>{title}</h1><article class="manual-content">{body}</article>
<footer>Confluence is the canonical source. This public mirror is under review.</footer></main></div>
<script src="{prefix}search-index.js" defer></script><script src="{prefix}search.js" defer></script></body></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path,
                        help="New empty private staging directory outside this repository")
    args = parser.parse_args()
    output = args.output.resolve()
    if output == REPO or REPO in output.parents:
        parser.error("Staging must be outside the repository.")
    if output.exists() and any(output.iterdir()):
        parser.error("Staging directory must be empty.")
    token = os.environ.get("CONFLUENCE_TOKEN") or windows_token()
    client = Confluence(token)
    pages = client.pages()
    recovered, recovered_cache = recover_attachments(client, pages)
    ids = {p["id"] for p in pages}
    converted = {}
    all_assets = set()
    gaps = []
    recoveries = []
    search_index = []
    for page in pages:
        converter = Converter(page, ids, recovered)
        converter.feed(page["body"])
        converted[page["id"]] = "".join(converter.out)
        all_assets.update(converter.assets)
        gaps.extend({"page": page["title"], "id": page["id"], "detail": gap} for gap in converter.gaps)
        recoveries.extend({"page": page["title"], "id": page["id"], "filename": name,
                           "attachment_source": recovered[name]} for name in converter.recoveries)
        search_index.append({"id": page["id"], "title": page["title"],
                             "text": " ".join(converter.text)})

    output.mkdir(parents=True, exist_ok=True)
    (output / "pages").mkdir(exist_ok=True)
    (output / "assets").mkdir(exist_ok=True)

    def download(url):
        content = recovered_cache.get(url)
        if content is None:
            content = client.fetch(url)
        (output / asset_name(url)).write_bytes(content)

    print(f"Staging {len(pages)} pages and {len(all_assets)} referenced attachments...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(download, sorted(all_assets)))

    for page in pages:
        target = output / ("index.html" if page["id"] == ROOT else "pages/" + page["id"] + ".html")
        target.write_text(page_html(page, pages, converted[page["id"]]), encoding="utf-8")
    for name in ("style.css", "search.js"):
        (output / name).write_bytes((REPO / "site-template" / name).read_bytes())
    index = json.dumps(search_index, ensure_ascii=True).replace("<", "\\u003c")
    (output / "search-index.js").write_text("window.manualSearchIndex = " + index + ";\n", encoding="utf-8")
    (output / ".nojekyll").touch()
    report = {"source": ORIGIN, "root": ROOT, "pages": len(pages),
              "downloaded_attachments": len(all_assets), "recovered_references": recoveries, "gaps": gaps}
    (output / "import-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Staged {len(pages)} pages, {len(all_assets)} attachments; "
          f"{len(recoveries)} recovered references; {len(gaps)} remaining source gaps.")
    print("Review the staging directory and import-report.json before publishing.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as error:
        print("Import failed:", error, file=sys.stderr)
        sys.exit(1)
