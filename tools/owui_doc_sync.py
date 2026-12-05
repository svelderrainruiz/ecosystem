#!/usr/bin/env python3
"""owui-doc-sync (ecosystem#64): keep one Open WebUI Knowledge base equal to the ecosystem wiki and the published
pages of ecosystem-site (SYS-REQ-041, SYS-REQ-042; decision D11 of Open Issue 5 in docs/installer-spec/syrs.md).

  python tools/owui_doc_sync.py build --out DIR
  python tools/owui_doc_sync.py sync --bundle DIR --base-url URL [--token-file FILE] [--kb NAME] [--dry-run]
  python tools/owui_doc_sync.py run --base-url URL [--token-file FILE] [--kb NAME] [--dry-run]

`build` fetches the two public sources and writes a bundle folder: one Markdown file per source page and
`manifest.json`, which traces every file to its page (the wiki page URL and the wiki commit, or the site page URL and
the fetch time) with the file's sha256. The wiki is a shallow `git clone` of its head; only `.md` and `.markdown` pages
count, and the special pages `_Sidebar`, `_Footer` and `_Header` do not. The site's pages come from its sitemap
(`sitemap-index.xml`, else `sitemap-0.xml`, else `sitemap.xml`), or from a crawl of its same-origin links when it has
none; each page's `<main>` (or `<body>`) becomes plain Markdown text, without nav, header, footer, script and style.
Each file starts with `Source: <page URL>`, and nothing else in it depends on the run, so an unchanged page gives the
same bytes and the same sha256.

`sync` makes the Knowledge base named `--kb` (default `ecosystem-public`) hold exactly the bundle's files. It creates
the Knowledge base if no Knowledge base has that name and matches files by content, not by name: the sha256 of the
bundle file that the job stores in the upload metadata (`meta.data.sha256`), else `meta.file_hash`. Content already
there under another name is kept under that name (the job never renames a file; such files are listed in the
summary's `name_differs`), a fully processed upload of this job that is not linked is linked again, removals run
before additions, a kept file whose text equals a removed one's is indexed again, and new content is uploaded and
linked. An edit made in the Open WebUI UI is overwritten only when the
source page changes. The job never deletes a file object: removing only unlinks, and its own uploads that end up
unlinked are listed in the summary (`unlinked_left`) for an admin to delete by hand. A file counts as this job's only
if the token's own user uploaded it (`user_id`, read from `GET /api/v1/auths/` or `GET /api/v1/users/user/status`)
and its metadata is `owner: owui-doc-sync` with this `kb`; metadata alone can be set by any uploader. If the user id
is unknown, no file is relinked. It writes no other Knowledge base. `--dry-run` reads and prints the plan,
and writes nothing. `run` is `build` into a temporary folder, then `sync`. `build` replaces an existing output folder
only if it holds exactly a bundle this tool wrote (its manifest and the files it lists), and refuses the current
folder or an ancestor, a filesystem root, a symlink, a git work tree and the tool's own folder before it fetches
anything; it stages the new bundle in a uniquely named sibling folder and never deletes recursively. Sitemap
entries, links and every redirect hop must be https pages under the site, with no query or fragment and no `.` or `..`
segment, backslash, encoded `/` or `\\`, or NUL at any level of percent-decoding.

The Open WebUI base URL comes from `--base-url` or `OWUI_BASE_URL`; there is no default. The API token is read from
`--token-file` (default `/etc/owui-commander.token`) and is never printed. It is sent only to the base URL's
origin: an Open WebUI redirect to another scheme (https to http included), host or port is refused, not followed.
Site requests never carry it. The last line on standard output is one JSON summary: `ok`, the counts `added`,
`updated`, `removed`, `unchanged`, `relinked` and `reindexed`, `own_user_known`, `unlinked_left` and `name_differs`
(count and files), `external_ignored` (count and Knowledge bases), and the source heads. Any failure exits 1 with
`ok` false and an `error`, never a traceback: a manifest or Open WebUI answer of the wrong shape is refused where it is
read.

Python standard library only. Endpoints are those of Open WebUI 0.13.4 (routers/knowledge.py and routers/files.py).
"""
import argparse
import datetime
import hashlib
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_WIKI_URL = "https://github.com/svelderrainruiz/ecosystem.wiki.git"
DEFAULT_SITE_URL = "https://svelderrainruiz.github.io/ecosystem-site/"
DEFAULT_KB = "ecosystem-public"
DEFAULT_TOKEN_FILE = "/etc/owui-commander.token"
DEFAULT_TIMEOUT = 120.0
KB_DESCRIPTION = ("Built only from the ecosystem GitHub wiki and ecosystem-site's published pages by owui-doc-sync "
                  "(SYS-REQ-041, SYS-REQ-042).")
MANIFEST = "manifest.json"
MANIFEST_SCHEMA = "owui-doc-sync/bundle@1"
GENERATOR = "owui-doc-sync"
OWNER = "owui-doc-sync"
WIKI_EXTENSIONS = (".md", ".markdown")
WIKI_SPECIAL = {"_sidebar", "_footer", "_header"}
SITEMAPS = ("sitemap-index.xml", "sitemap-0.xml", "sitemap.xml")
MAX_PAGES = 2000
MAX_BYTES = 20 * 1024 * 1024
NAME_RE = re.compile(r"[A-Za-z0-9._-]+\.md")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
USER_AGENT = "owui-doc-sync/1 (ecosystem#64)"


class SyncError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def log(message):
    print(f"owui-doc-sync: {message}", file=sys.stderr, flush=True)


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(prefix, parts):
    stem = "__".join(re.sub(r"[^A-Za-z0-9._-]", "_", part) for part in parts if part) or "index"
    return f"{prefix}_{stem}.md"


FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
PRE_FENCE = "\x01"


def normalise_text(text):
    """Strip trailing whitespace and collapse runs of blank lines to one, but only in prose: lines inside fenced code
    blocks (Markdown fences and the fences written for <pre>) are kept byte for byte, apart from line endings."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out, fence = [], None
    for raw in text.split("\n"):
        line = raw.rstrip()
        if fence:
            match = FENCE_RE.match(line)
            closes = bool(match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence)
                          and not line.strip().lstrip(fence[0]))
            out.append(line if closes else raw)
            if closes:
                fence = None
            continue
        match = FENCE_RE.match(line)
        if match:
            fence = match.group(1)
        elif not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"


def page_document(source_url, body):
    return normalise_text(f"Source: {source_url}\n\n{body}").encode("utf-8")


# ---------------------------------------------------------------- wiki


def wiki_page_base(wiki_url):
    if wiki_url.endswith(".wiki.git"):
        return wiki_url[: -len(".wiki.git")] + "/wiki/"
    return wiki_url.rstrip("/") + "/"


def run_git(args, timeout, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        # Git writes paths as UTF-8 bytes; the locale codepage (e.g. cp1252) would garble non-ASCII names.
        result = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, encoding="utf-8",
                                errors="replace", timeout=timeout)
    except FileNotFoundError as error:
        raise SyncError("git is not on PATH") from error
    except subprocess.TimeoutExpired as error:
        raise SyncError(f"git {args[0]} timed out after {timeout:g} s") from error
    if result.returncode != 0:
        raise SyncError(f"git {args[0]} failed (exit {result.returncode}): {result.stderr.strip()[:500]}")
    return result.stdout


def outside_clone(path, root):
    """True when path is a symlink or resolves outside root (an already resolved clone directory)."""
    if path.is_symlink():
        return True
    try:
        return not path.resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return True


def git_regular_files(clone, timeout):
    """Posix paths git records as regular files (mode 100644 or 100755); symlinks (120000) and the rest are left out."""
    listing = run_git(["ls-files", "-s", "-z"], timeout, cwd=clone)
    regular = set()
    for entry in listing.split("\0"):
        meta, tab, path = entry.partition("\t")
        if tab and meta.split(" ", 1)[0] in ("100644", "100755"):
            regular.add(path)
    return regular


def fetch_wiki(wiki_url, workdir, timeout):
    """Shallow-clone the wiki head; return (commit, [(name, document bytes, record)])."""
    clone = Path(workdir) / "wiki"
    run_git(["clone", "--quiet", "-c", "core.symlinks=false", "--depth", "1", "--no-tags", wiki_url, str(clone)],
            timeout)
    commit = run_git(["rev-parse", "HEAD"], timeout, cwd=clone).strip()
    root = clone.resolve()
    regular = git_regular_files(clone, timeout)
    base = wiki_page_base(wiki_url)
    pages = []
    for path in sorted(clone.rglob("*")):
        rel = path.relative_to(clone)
        if rel.parts[0] == ".git" or path.suffix.lower() not in WIKI_EXTENSIONS:
            continue
        if rel.as_posix() not in regular or outside_clone(path, root) or not path.is_file():
            log(f"skipped wiki path {rel.as_posix()}: not a regular file in the wiki commit")
            continue
        if path.stem.lower() in WIKI_SPECIAL:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise SyncError(f"wiki page {rel.as_posix()} is not UTF-8") from error
        source_url = base + urllib.parse.quote(path.stem)
        name = safe_name("wiki", [*rel.parent.parts, path.stem])
        record = {"source_type": "wiki", "source_url": source_url, "wiki_path": rel.as_posix(),
                  "wiki_commit": commit}
        pages.append((name, page_document(source_url, text), record))
    return commit, pages


# ---------------------------------------------------------------- site


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def allowed_hop(url, site_url):
    """A site request or redirect target: under the site, with https (http only on a loopback host, for tests)."""
    parts = urllib.parse.urlsplit(url)
    secure = parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS)
    return secure and under_site(url, site_url)


class SiteRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to another https page of the site; refuse any other origin, path or scheme."""

    def __init__(self, site_url):
        super().__init__()
        self.site_url = site_url

    def http_error_302(self, req, fp, code, msg, headers):
        location = headers.get("location") or headers.get("uri")
        if location:
            target = urllib.parse.urljoin(req.full_url, location)
            if not allowed_hop(target, self.site_url):
                fp.close()
                raise SyncError(f"GET {req.full_url}: refusing a redirect to {target}, which is not under "
                                f"{self.site_url}")
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def http_get(url, timeout, site_url):
    return fetch_url(url, timeout, site_url)[:4]


def fetch_url(url, timeout, site_url):
    """GET a site URL; returns (status, content type, body, charset, final URL after any redirect)."""
    if not allowed_hop(url, site_url):
        raise SyncError(f"refusing to fetch {url}, which is not an https page under {site_url}")
    opener = urllib.request.build_opener(SiteRedirectHandler(site_url))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=timeout) as response:
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise SyncError(f"GET {url}: more than {MAX_BYTES} bytes")
            charset = response.headers.get_content_charset() or "utf-8"
            final = response.geturl()
            if not allowed_hop(final, site_url):
                raise SyncError(f"GET {url}: ended at {final}, which is not an https page under {site_url}")
            return response.status, response.headers.get_content_type(), data, charset, final
    except urllib.error.HTTPError as error:
        error.close()
        return error.code, "", b"", "utf-8", url
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise SyncError(f"GET {url}: {getattr(error, 'reason', error)}") from error


ENCODED_UNSAFE_RE = re.compile(r"%(2f|5c|00)", re.IGNORECASE)


def under_site(url, site_url):
    """True for a page URL of the site: same scheme and host, a path under the site's path, no query or fragment,
    and no `.` or `..` segment, backslash, encoded `/` or `\\`, or NUL at any level of percent-decoding."""
    try:
        parts, site = urllib.parse.urlsplit(url), urllib.parse.urlsplit(site_url)
    except ValueError:
        return False
    if parts.query or parts.fragment or "#" in url or "?" in url:
        return False
    if (parts.scheme.lower(), parts.netloc.lower()) != (site.scheme.lower(), site.netloc.lower()):
        return False
    path = parts.path
    if not path.startswith(site.path) or not path.startswith("/"):
        return False
    for _ in range(5):
        if ENCODED_UNSAFE_RE.search(path) or "\\" in path or "\x00" in path:
            return False
        if any(segment in (".", "..") for segment in path.split("/")):
            return False
        try:
            decoded = urllib.parse.unquote(path, errors="strict")
        except UnicodeDecodeError:
            return False
        if decoded == path:
            return True
        path = decoded
    return False


def xml_locs(data, url):
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise SyncError(f"{url} is not valid XML: {error}") from error
    kind = root.tag.rsplit("}", 1)[-1]
    locs = [(el.text or "").strip() for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "loc"]
    return kind, [loc for loc in locs if loc]


def discover_site_pages(site_url, timeout):
    """Return (method, sorted page URLs) from the sitemap, or from a crawl when the site has no sitemap."""
    for sitemap in SITEMAPS:
        url = site_url + sitemap
        status, _type, data, _charset = http_get(url, timeout, site_url)
        if status == 404:
            continue
        if status != 200:
            raise SyncError(f"GET {url}: HTTP {status}")
        pages, queue, seen = set(), [url], set()
        while queue:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            if current != url:
                status, _type, data, _charset = http_get(current, timeout, site_url)
                if status != 200:
                    raise SyncError(f"GET {current}: HTTP {status}")
            kind, locs = xml_locs(data, current)
            for loc in locs:
                if not under_site(loc, site_url):
                    log(f"skipped sitemap entry {loc}: not a page under {site_url}")
                    continue
                if kind == "sitemapindex":
                    queue.append(loc)
                else:
                    pages.add(loc)
        if not pages:
            raise SyncError(f"{url} lists no page of {site_url}")
        return f"sitemap:{sitemap}", sorted(pages)
    return "crawl", crawl_site(site_url, timeout)


class LinkParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def crawl_site(site_url, timeout):
    """Follow same-site links from the root. A page reached through a redirect (say /guide to /guide/) counts once,
    under its final URL, and its relative links resolve against that URL, as a browser's do."""
    pages, queue, seen, done = [], [site_url], {site_url}, set()
    while queue:
        requested = queue.pop(0)
        status, content_type, data, charset, url = fetch_url(requested, timeout, site_url)
        if status != 200:
            raise SyncError(f"GET {requested}: HTTP {status}")
        seen.add(url)
        if content_type != "text/html" or url in done:
            continue
        done.add(url)
        pages.append(url)
        if len(pages) > MAX_PAGES:
            raise SyncError(f"crawl of {site_url} found more than {MAX_PAGES} pages")
        parser = LinkParser()
        parser.feed(data.decode(charset, errors="replace"))
        parser.close()
        for href in parser.links:
            link = urllib.parse.urldefrag(urllib.parse.urljoin(url, href))[0]
            parts = urllib.parse.urlsplit(link)
            suffix = Path(parts.path).suffix.lower()
            if suffix not in ("", ".html", ".htm") or not under_site(link, site_url) or link in seen:
                continue
            seen.add(link)
            queue.append(link)
    return sorted(pages)


class HTMLToText(html.parser.HTMLParser):
    """Plain Markdown-ish text of a page: the `<main>` element if there is one, else the whole body."""

    SKIP_TAGS = {"script", "style", "nav", "noscript", "svg", "template", "button", "select", "footer", "iframe",
                 "canvas", "head", "form", "dialog"}
    SKIP_CLASSES = {"sl-anchor-link"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    BLOCK = {"p", "div", "section", "article", "main", "table", "ul", "ol", "blockquote", "dl", "dt", "dd", "figure",
             "figcaption", "details", "summary", "aside", "body", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.all_parts, self.main_parts = [], []
        self.main_depth = 0
        self.main_seen = False
        self.skip_tag, self.skip_nest = None, 0
        self.pre = 0
        self.lists = 0
        self.title = []
        self.in_title = False
        self.after_link = False

    def emit(self, text):
        if "\n" in text or "\x00" in text or text.strip():
            self.after_link = False
        self.all_parts.append(text)
        if self.main_depth:
            self.main_parts.append(text)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if self.skip_tag:
            if tag == self.skip_tag and tag not in self.VOID:
                self.skip_nest += 1
            return
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        hidden = "hidden" in attributes or attributes.get("aria-hidden") == "true"
        page_header = tag == "header" and not self.main_depth
        if (tag in self.SKIP_TAGS or page_header or classes & self.SKIP_CLASSES or hidden) and tag not in self.VOID:
            self.skip_tag, self.skip_nest = tag, 1
            return
        if tag == "main":
            self.main_depth += 1
            self.main_seen = True
        if tag == "a" and self.after_link and not self.pre:
            # Adjacent links (Starlight's link buttons) would otherwise run their texts together.
            self.emit(" · ")
        if tag == "pre":
            self.pre += 1
            if self.pre == 1:
                self.emit(f"\n\n{PRE_FENCE}\n")
        elif self.pre:
            if tag == "br":
                # Each <br> in preformatted text is a line break of its own, so <br><br> leaves a blank line.
                self.emit("\x00")
            elif tag in self.BLOCK:
                self.pre_break()
        elif re.fullmatch(r"h[1-6]", tag):
            self.emit("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self.emit("\n" + "  " * max(self.lists - 1, 0) + "- ")
        elif tag in ("ul", "ol"):
            self.lists += 1
            self.emit("\n")
        elif tag == "br":
            self.emit("\n")
        elif tag == "code":
            self.emit("`")
        elif tag == "tr":
            self.emit("\n|")
        elif tag in ("td", "th"):
            self.emit(" ")
        elif tag in self.BLOCK:
            self.emit("\n\n")

    def handle_startendtag(self, tag, attrs):
        if not self.skip_tag and tag == "br":
            if self.pre:
                self.emit("\x00")
            else:
                self.emit("\n")

    def pre_break(self):
        last = next((part for part in reversed(self.all_parts) if part), "")
        if not last.endswith(("\x00", "\n")):
            self.emit("\x00")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_nest -= 1
                if self.skip_nest == 0:
                    self.skip_tag = None
            return
        if tag == "pre":
            self.pre = max(self.pre - 1, 0)
            if not self.pre:
                self.pre_break()
                self.emit(f"\n{PRE_FENCE}\n\n")
        elif self.pre:
            pass
        elif re.fullmatch(r"h[1-6]", tag):
            self.emit("\n\n")
        elif tag in ("ul", "ol"):
            self.lists = max(self.lists - 1, 0)
            self.emit("\n")
        elif tag == "code":
            self.emit("`")
        elif tag in ("td", "th"):
            self.emit(" |")
        elif tag in self.BLOCK:
            self.emit("\n\n")
        if tag == "a" and not self.pre:
            self.after_link = True
        if tag == "main" and self.main_depth:
            self.emit("\n")
            self.main_depth -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if self.skip_tag:
            return
        # NUL and the fence marker are this parser's own markers; they are not text.
        data = data.replace("\x00", "").replace(PRE_FENCE, "")
        if self.pre:
            self.emit(data.replace("\n", "\x00"))
        else:
            self.emit(re.sub(r"\s+", " ", data))

    def text(self):
        raw = "".join(self.main_parts if self.main_seen else self.all_parts)
        lines = []
        for line in raw.split("\n"):
            if "\x00" in line:
                segments = line.split("\x00")
                if line.endswith("\x00"):
                    segments.pop()
                lines.extend(segments)
            else:
                lines.append(re.sub(r" {2,}", " ", line).strip() if not line.lstrip().startswith("- ")
                             else re.sub(r"(?<=\S) {2,}", " ", line.rstrip()))
        return normalise_text("\n".join(fence_pre_blocks(lines)))


def fence_pre_blocks(lines):
    """Replace each pair of PRE_FENCE marker lines with a backtick fence longer than any backtick run in the block,
    so no line of the code can close it early."""
    out, start = [], None
    for index, line in enumerate(lines):
        if line != PRE_FENCE:
            if start is None:
                out.append(line)
            continue
        if start is None:
            start = index
            continue
        block = lines[start + 1:index]
        longest = max((len(run) for code in block for run in re.findall(r"`+", code)), default=0)
        fence = "`" * max(3, longest + 1)
        out.extend([fence, *block, fence])
        start = None
    if start is not None:
        out.extend(lines[start + 1:])
    return out


def html_to_text(markup):
    parser = HTMLToText()
    parser.feed(markup)
    parser.close()
    return " ".join("".join(parser.title).split()), parser.text()


def fetch_site(site_url, timeout):
    method, urls = discover_site_pages(site_url, timeout)
    pages = []
    for url in urls:
        status, content_type, data, charset = http_get(url, timeout, site_url)
        if status != 200:
            raise SyncError(f"GET {url}: HTTP {status}")
        if content_type != "text/html":
            raise SyncError(f"GET {url}: {content_type or 'no content type'}, not text/html")
        fetched_at = utc_now()
        _title, text = html_to_text(data.decode(charset, errors="replace"))
        rel = urllib.parse.unquote(urllib.parse.urlsplit(url).path[len(urllib.parse.urlsplit(site_url).path):])
        parts = [part for part in rel.split("/") if part]
        if parts and parts[-1].lower() in ("index.html", "index.htm"):
            parts.pop()
        elif parts and parts[-1].lower().endswith((".html", ".htm")):
            parts[-1] = parts[-1].rsplit(".", 1)[0]
        record = {"source_type": "site", "source_url": url, "fetched_at": fetched_at}
        pages.append((safe_name("site", parts), page_document(url, text), record))
    return method, pages


# ---------------------------------------------------------------- bundle


def read_json(path):
    """Parse a UTF-8 JSON file. Unreadable, non-UTF-8, invalid or too deeply nested JSON is a SyncError; the caller
    checks the shape of what it gets."""
    try:
        return json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise SyncError(f"cannot read {path}: {error}") from None


def check_manifest(manifest, where):
    """Check the shape of a bundle manifest; return its entries by name. Anything this tool would not have written
    (not an object, another generator or schema, no files, an entry that is not an object, a name, source URL or
    sha256 that is not a well-formed string, sources that are not objects of strings) is a SyncError."""
    if not isinstance(manifest, dict):
        raise SyncError(f"{where}: not a JSON object")
    if manifest.get("schema") != MANIFEST_SCHEMA or manifest.get("generator") != GENERATOR:
        raise SyncError(f"{where}: not a {GENERATOR} bundle with schema {MANIFEST_SCHEMA}")
    if not isinstance(manifest.get("files"), list) or not manifest["files"]:
        raise SyncError(f"{where}: no files; refusing to sync an empty bundle")
    sources = manifest.get("sources", {})
    if not isinstance(sources, dict):
        raise SyncError(f"{where}: sources is not an object")
    for kind, keys in (("wiki", ("url", "commit")), ("site", ("url", "fetched_at"))):
        source = sources.get(kind, {})
        if not isinstance(source, dict) or any(not isinstance(source.get(key, ""), str) for key in keys):
            raise SyncError(f"{where}: sources.{kind} is not an object of strings")
    entries = {}
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise SyncError(f"{where}: a files entry is not an object")
        name = entry.get("name")
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or name in entries:
            raise SyncError(f"{where}: bad or duplicate entry {name!r}")
        if not isinstance(entry.get("source_url"), str) or not entry["source_url"]:
            raise SyncError(f"{where}: entry {name!r} has no source_url string")
        if not isinstance(entry.get("sha256"), str) or not SHA256_RE.fullmatch(entry["sha256"]):
            raise SyncError(f"{where}: entry {name!r} has no sha256 string")
        entries[name] = entry
    return entries


def bundle_names(folder):
    """The file names an existing bundle may hold (its manifest and the files it lists), or None if folder holds no
    well-formed manifest this tool wrote."""
    try:
        entries = check_manifest(read_json(folder / MANIFEST), folder / MANIFEST)
    except SyncError:
        return None
    return set(entries) | {MANIFEST}


def check_out(out):
    """Resolve the bundle folder and refuse, before anything is fetched or deleted, a folder that is a symlink, a
    filesystem root, the current folder or one of its ancestors, a git work tree (a folder with `.git`), the folder
    holding this tool, or an existing folder that is not exactly a bundle this tool wrote (its manifest and the files
    the manifest lists, nothing else). Staging happens in the resolved folder's parent, which is never inside it."""
    given = Path(out)
    absolute = Path(os.path.abspath(given))
    if absolute.is_symlink():
        raise SyncError(f"{given} is a symlink; refusing to replace it")
    out = absolute.resolve()
    cwd = Path.cwd().resolve()
    tool = Path(__file__).resolve()
    if out.parent == out:
        raise SyncError(f"{given} is a filesystem root; refusing to write a bundle there")
    if out == cwd or out in cwd.parents:
        raise SyncError(f"{given} is the current folder or one of its ancestors; refusing to replace it")
    if out in tool.parents or (out / ".git").exists():
        raise SyncError(f"{given} holds this tool or a git work tree; refusing to replace it")
    if out.exists() or out.is_symlink():
        if not out.is_dir():
            raise SyncError(f"{given} is not a folder; refusing to replace it")
        names = bundle_names(out)
        content = list(out.iterdir())
        if content and (names is None or any(path.name not in names or path.is_symlink() or not path.is_file()
                                             for path in content)):
            raise SyncError(f"{given} is not empty and is not exactly a bundle written by {GENERATOR}; refusing to "
                            "replace it")
    return out


def remove_bundle(out):
    """Delete an existing bundle file by file (never a recursive delete), after checking it again."""
    out = check_out(out)
    if out.exists():
        for path in out.iterdir():
            path.unlink()
        out.rmdir()


def write_bundle(out, wiki, site):
    out = check_out(out)
    files = []
    seen = {}
    for name, data, record in [*wiki["pages"], *site["pages"]]:
        if name in seen:
            raise SyncError(f"two pages map to the bundle file {name}: {seen[name]} and {record['source_url']}")
        seen[name] = record["source_url"]
        files.append((name, data, record))
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".owui-doc-sync-", dir=out.parent))
    try:
        entries = []
        for name, data, record in sorted(files, key=lambda item: item[0]):
            (staging / name).write_bytes(data)
            entries.append({"name": name, **record, "sha256": sha256_bytes(data), "size": len(data)})
        manifest = {
            "generator": GENERATOR,
            "schema": MANIFEST_SCHEMA,
            "generated_at": utc_now(),
            "sources": {
                "wiki": {"url": wiki["url"], "commit": wiki["commit"], "pages": len(wiki["pages"])},
                "site": {"url": site["url"], "discovery": site["method"], "fetched_at": site["fetched_at"],
                         "pages": len(site["pages"])},
            },
            "files": entries,
        }
        (staging / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                                        newline="\n")
        remove_bundle(out)
        staging.rename(out)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return manifest


def build(out, wiki_url, site_url, timeout):
    check_out(out)
    if not site_url.endswith("/"):
        site_url += "/"
    with tempfile.TemporaryDirectory(prefix="owui-doc-sync-") as workdir:
        log(f"fetching wiki {wiki_url}")
        commit, wiki_pages = fetch_wiki(wiki_url, workdir, timeout)
    log(f"fetching site {site_url}")
    site_started = utc_now()
    method, site_pages = fetch_site(site_url, timeout)
    manifest = write_bundle(
        out,
        {"url": wiki_url, "commit": commit, "pages": wiki_pages},
        {"url": site_url, "method": method, "fetched_at": site_started, "pages": site_pages},
    )
    log(f"bundle {out}: {len(wiki_pages)} wiki pages at {commit[:12]}, {len(site_pages)} site pages ({method})")
    return manifest


def load_bundle(bundle):
    """Read and check a bundle: every file is in the manifest with its sha256, and there is no other file."""
    bundle = Path(bundle)
    manifest = read_json(bundle / MANIFEST)
    entries = check_manifest(manifest, bundle / MANIFEST)
    try:
        present = {path.name for path in bundle.iterdir() if path.name != MANIFEST}
    except OSError as error:
        raise SyncError(f"cannot list {bundle}: {error}") from None
    if present != set(entries):
        extra, missing = sorted(present - set(entries)), sorted(set(entries) - present)
        raise SyncError(f"bundle {bundle} does not match its manifest: extra {extra}, missing {missing}")
    files = {}
    for name, entry in entries.items():
        try:
            data = (bundle / name).read_bytes()
        except OSError as error:
            raise SyncError(f"cannot read bundle file {name}: {error}") from None
        if sha256_bytes(data) != entry["sha256"]:
            raise SyncError(f"bundle file {name}: sha256 does not match the manifest")
        files[name] = (data, entry)
    return manifest, files


# ---------------------------------------------------------------- Open WebUI


DEFAULT_PORTS = {"http": 80, "https": 443}
ERROR_DETAIL = 500


def origin(url):
    """(scheme, host, port) with a lowercase scheme and host and the scheme's default port filled in; None if the URL
    has no http(s) scheme or host, or a bad port."""
    try:
        parts = urllib.parse.urlsplit(url)
        scheme = parts.scheme.lower()
        port = parts.port or DEFAULT_PORTS.get(scheme)
    except ValueError:
        return None
    if scheme not in DEFAULT_PORTS or not parts.hostname:
        return None
    return scheme, parts.hostname.lower(), port


class ApiRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow an Open WebUI redirect, which carries the token, only within the base URL's origin: another scheme
    (https to http included), host or port is refused and never requested."""

    def __init__(self, base_url):
        super().__init__()
        self.origin = origin(base_url)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.origin is None or origin(newurl) != self.origin:
            fp.close()
            raise SyncError(f"{req.get_method()} {req.full_url}: refusing a redirect to {newurl}, which is not on the "
                            f"Open WebUI origin; the token is never sent there", code)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class OpenWebUI:
    """The Open WebUI 0.13.4 Knowledge and Files endpoints that the sync uses (see the README)."""

    def __init__(self, base_url, token, timeout):
        self.base_url = base_url.rstrip("/")
        if origin(self.base_url) is None:
            raise SyncError(f"the Open WebUI base URL must be an http(s) URL with a host: {base_url}")
        self._token = token
        self.timeout = timeout
        self._opener = urllib.request.build_opener(ApiRedirectHandler(self.base_url))

    def redact(self, text):
        """Mask the token, and a trailing fragment of 4 or more characters that starts it (a body cut mid-token)."""
        token = self._token
        if not token:
            return text
        text = text.replace(token, "***")
        for size in range(min(len(token) - 1, len(text)), 3, -1):
            if text.endswith(token[:size]):
                return text[:-size] + "***"
        return text

    def request(self, method, path, body=None, content_type="application/json"):
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json", "User-Agent": USER_AGENT}
        if body is not None and content_type == "application/json":
            body = json.dumps(body).encode("utf-8")
        if body is not None:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(self.base_url + path, data=body, method=method, headers=headers)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                data = response.read()
        except urllib.error.HTTPError as error:
            # Read past the cutoff by the token's length, so a token that straddles it is masked whole before
            # the cut, and mask again after it.
            with error:
                detail = error.read(ERROR_DETAIL + len(self._token.encode("utf-8"))).decode("utf-8", errors="replace")
            detail = self.redact(self.redact(detail)[:ERROR_DETAIL])
            raise SyncError(self.redact(f"{method} {path}: HTTP {error.code}: {detail}"), error.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise SyncError(self.redact(f"{method} {path}: {getattr(error, 'reason', error)}")) from None
        try:
            return json.loads(data) if data else None
        except (ValueError, RecursionError):
            raise SyncError(f"{method} {path}: response is not JSON") from None

    def request_object(self, method, path, body=None, content_type="application/json"):
        """request() for an endpoint that answers with a JSON object; any other answer is a SyncError."""
        result = self.request(method, path, body, content_type)
        if not isinstance(result, dict):
            raise SyncError(f"{method} {path}: response is not a JSON object")
        return result

    def paged(self, path, kind):
        """(items, external) of a paged list ({"items": [...], "total": n}, knowledge.py:176-224 and 1374,
        files.py:524-544; total counts the whole query, models/files.py:266-272), each item checked with
        check_item(kind). Both fields must be there on every page, total must be a count that stays the same, and the
        pages must deliver exactly total items: a missing field, a short list or an extra item is a SyncError, never a
        smaller list.

        The Knowledge base list adds the stores of external knowledge connections to its first page only, and counts
        them in that page's total alone (models/knowledge.py:374-383). They are returned apart in `external`, are
        valid only on page 1, and the rest of the list must match the total less their number."""
        items, external, page, expected = [], [], 1, None
        while True:
            separator = "&" if "?" in path else "?"
            where = f"GET {path}{separator}page={page}"
            result = self.request_object("GET", f"{path}{separator}page={page}")
            if "items" not in result or "total" not in result:
                raise SyncError(f"{where}: the answer lacks items or total")
            batch, total = result["items"], result["total"]
            if not isinstance(batch, list):
                raise SyncError(f"{where}: items is not a list")
            if not isinstance(total, int) or isinstance(total, bool) or total < 0:
                raise SyncError(f"{where}: total is not a count")
            if kind == "knowledge":
                virtual = [item for item in batch if is_external_knowledge(item)]
                if virtual and page != 1:
                    raise SyncError(f"{where}: an external Knowledge base on a page after the first")
                for item in virtual:
                    if not isinstance(item.get("id"), str) or not item["id"] or not isinstance(item.get("name"), str):
                        raise SyncError(f"{where}: an external Knowledge base has no id or name string")
                external.extend(virtual)
                batch = [item for item in batch if not is_external_knowledge(item)]
                total -= len(virtual)
                if total < 0:
                    raise SyncError(f"{where}: total is lower than the external Knowledge bases")
            if expected is None:
                expected = total
            elif total != expected:
                raise SyncError(f"{where}: total changed from {expected} to {total} between pages")
            items.extend(check_item(item, where, kind) for item in batch)
            if len(items) > total:
                raise SyncError(f"{where}: {len(items)} items, more than the total {total}")
            if len(items) == total:
                return items, external
            if not batch:
                raise SyncError(f"{where}: the pages end after {len(items)} items, fewer than the total {total}")
            page += 1
            if page > 10000:
                raise SyncError(f"GET {path}: too many pages")

    def own_user_id(self):
        """The id of the token's user, or None when it cannot be told.

        GET /api/v1/auths/ (auths.py:185-233) returns `id` but only for a session token (get_human_user,
        utils/auth.py:769-772). For an API key, GET /api/v1/users/user/status (users.py:566-577) returns the caller's
        user record, `id` included (models/users.py:180-181), while users.enable_status is on (the default,
        config.py:2127)."""
        for path in ("/api/v1/auths/", "/api/v1/users/user/status"):
            try:
                info = self.request("GET", path)
            except SyncError as error:
                if error.status in (401, 403):
                    continue
                return None
            user_id = info.get("id") if isinstance(info, dict) else None
            if isinstance(user_id, str) and user_id:
                return user_id
        return None

    def knowledge_bases(self):
        """(Knowledge bases in the database, external ones listed only for the summary)."""
        return self.paged("/api/v1/knowledge/", "knowledge")

    def create_knowledge(self, name):
        return self.request("POST", "/api/v1/knowledge/create", {"name": name, "description": KB_DESCRIPTION})

    def knowledge_files(self, kb_id):
        return self.paged(f"/api/v1/knowledge/{urllib.parse.quote(kb_id)}/files", "file")[0]

    def upload(self, name, data, metadata):
        """Upload and process a file synchronously (files.py:296); return (file id, processing status)."""
        boundary = uuid.uuid4().hex
        body = b"".join([
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="metadata"\r\n\r\n',
            json.dumps(metadata).encode("utf-8"), b"\r\n",
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'.encode(),
            b"Content-Type: text/markdown\r\n\r\n", data, b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])
        result = self.request("POST", "/api/v1/files/?process=true&process_in_background=false", body,
                              f"multipart/form-data; boundary={boundary}")
        if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
            raise SyncError(f"upload of {name}: no file id in the response")
        return result["id"], self.process_status(result["id"])

    def process_status(self, file_id):
        """`completed` once the file's text is extracted and indexed (files.py:663-712, retrieval.py:1669)."""
        return self.request_object("GET", f"/api/v1/files/{urllib.parse.quote(file_id)}/process/status").get("status")

    def add_file(self, kb_id, file_id):
        self.request("POST", f"/api/v1/knowledge/{urllib.parse.quote(kb_id)}/file/add", {"file_id": file_id})

    def unlink_file(self, kb_id, file_id):
        """Remove a file from one Knowledge base only; the file object stays (knowledge.py:1701-1764 with
        delete_file=false)."""
        self.request("POST", f"/api/v1/knowledge/{urllib.parse.quote(kb_id)}/file/remove?delete_file=false",
                     {"file_id": file_id})

    def reindex_file(self, kb_id, file_id):
        """Re-index a linked file in the Knowledge base's vectors (knowledge.py:1612-1690)."""
        self.request("POST", f"/api/v1/knowledge/{urllib.parse.quote(kb_id)}/file/update", {"file_id": file_id})

    def files(self):
        return self.paged("/api/v1/files/?content=false", "file")[0]


def is_external_knowledge(item):
    """A store of an external knowledge connection that 0.13.4 lists as a virtual Knowledge base: owned by no one
    (user_id '') and marked meta.source 'external' (retrieval/external.py:520-540). Nothing else with an empty
    user_id is accepted."""
    return (isinstance(item, dict) and item.get("user_id") == "" and isinstance(item.get("meta"), dict)
            and item["meta"].get("source") == "external")


def check_item(item, where, kind):
    """Check a Knowledge base ("knowledge") or file ("file") record from a list before anything reads it. Every field
    the job reads must be present, not defaulted: a Knowledge base has string id, user_id and name
    (models/knowledge.py:83-97); a file has string id, user_id and filename and a hash that is a string or null
    (models/files.py:77-84; FileUserResponse, models/knowledge.py:176-180, adds no field the job reads), and a meta
    that is null or an object whose name and file_hash, if present, are strings or null (models/files.py:52-58).
    meta.data may be anything: remote_hash and ours read it only when it is an object."""
    if not isinstance(item, dict):
        raise SyncError(f"{where}: an item is not an object")
    for key in ("id", "user_id"):
        if not isinstance(item.get(key), str) or not item[key]:
            raise SyncError(f"{where}: an item has no {key} string")
    name_key = "name" if kind == "knowledge" else "filename"
    if not isinstance(item.get(name_key), str):
        raise SyncError(f"{where}: item {item['id']!r} has no {name_key} string")
    if kind == "file":
        for key in ("hash", "meta"):
            if key not in item:
                raise SyncError(f"{where}: item {item['id']!r} has no {key}")
        if item["hash"] is not None and not isinstance(item["hash"], str):
            raise SyncError(f"{where}: item {item['id']!r} has a hash that is not a string")
        meta = item["meta"]
        if meta is not None and not isinstance(meta, dict):
            raise SyncError(f"{where}: item {item['id']!r} has a meta that is not an object")
        for key in ("name", "file_hash"):
            if (meta or {}).get(key) is not None and not isinstance(meta[key], str):
                raise SyncError(f"{where}: item {item['id']!r} has a meta.{key} that is not a string")
    return item


def remote_name(item):
    return (item["meta"] or {}).get("name") or item["filename"]


def remote_hash(item):
    """The sha256 of the bundle file: the one this job stored in the upload metadata, else meta.file_hash (the sha256
    of the uploaded bytes, files.py:438-461)."""
    meta = item["meta"] or {}
    data = meta.get("data") or {}
    own = data.get("sha256") if isinstance(data, dict) else None
    return own if isinstance(own, str) and own else meta.get("file_hash")


def ours(item, kb_name, own_id):
    """True only for a file the job's own user uploaded with the job's metadata: metadata alone can be spoofed by any
    uploader (files.py:360/459 store the client's metadata as is), so the uploader id must match too."""
    data = (item["meta"] or {}).get("data") or {}
    return (bool(own_id) and item["user_id"] == own_id and isinstance(data, dict)
            and data.get("owner") == OWNER and data.get("kb") == kb_name)


def plan_sync(files, remote, orphans):
    """Match the bundle to the Knowledge base by content hash (remote_hash), not by name; the job never renames a
    file, so a name only matters for display.

    remote: files linked to the Knowledge base. orphans: files this job uploaded for it that are not linked and are
    fully processed. Returns a dict: keep (names), relink ((name, item)), upload (names), remove (items linked to the
    Knowledge base that no page needs), reindex (kept items that share the extracted-text hash of a removed item),
    name_differs ((name, item) kept or relinked under another name), updated (names whose old file with the same name
    is removed)."""
    by_hash = {}
    for item in [*remote, *orphans]:
        by_hash.setdefault(remote_hash(item), []).append(item)
    remote_ids = {item["id"] for item in remote}
    used = set()
    plan = {"keep": [], "relink": [], "upload": [], "name_differs": []}
    kept = []
    for name in sorted(files):
        candidates = [item for item in by_hash.get(files[name][1]["sha256"], []) if item["id"] not in used]
        # Prefer a linked file, then one with the right name.
        candidates.sort(key=lambda item: (item["id"] not in remote_ids, remote_name(item) != name))
        if not candidates:
            plan["upload"].append(name)
            continue
        item = candidates[0]
        used.add(item["id"])
        if remote_name(item) != name:
            plan["name_differs"].append((name, item))
        if item["id"] not in remote_ids:
            plan["relink"].append((name, item))
            continue
        kept.append(item)
        plan["keep"].append(name)
    plan["remove"] = [item for item in remote if item["id"] not in used]
    # Removing a file also deletes every vector with its extracted-text hash (knowledge.py:1751-1755), so a kept file
    # with the same text loses its vectors and must be indexed again.
    removed_text = {item["hash"] for item in plan["remove"]} - {None, ""}
    plan["reindex"] = [item for item in kept if item["hash"] in removed_text]
    removed_names = {remote_name(item) for item in plan["remove"]}
    new = {*plan["upload"], *(name for name, _item in plan["relink"])}
    plan["updated"] = sorted(new & removed_names)
    return plan


def sync(client, files, kb_name, dry_run, summary):
    """Make the Knowledge base hold exactly the bundle's files. The job never deletes a file object: removing only
    unlinks, and its own uploads that end up unlinked are listed in the summary for an admin to purge."""
    # External Knowledge bases are never the target and never a name clash; they are only listed.
    knowledge_bases, external = client.knowledge_bases()
    summary["external_ignored"] = {"count": len(external),
                                   "knowledge_bases": [{"id": kb["id"], "name": kb["name"]} for kb in external]}
    if external:
        log(f"ignored {len(external)} external Knowledge base(s): " + ", ".join(kb["name"] for kb in external))
    matches = [kb for kb in knowledge_bases if kb["name"] == kb_name]
    if len(matches) > 1:
        raise SyncError(f"{len(matches)} Knowledge bases are named {kb_name!r}; refusing to choose one")
    kb_id = matches[0]["id"] if matches else None
    remote = client.knowledge_files(kb_id) if kb_id else []
    remote_ids = {item["id"] for item in remote}
    own_id = client.own_user_id()
    if not own_id:
        log("the token's user id is unknown: no file counts as this job's, so none is relinked")
    orphans = [item for item in client.files() if ours(item, kb_name, own_id) and item["id"] not in remote_ids]
    needed = {entry["sha256"] for _data, entry in files.values()}
    # Only a fully processed orphan has its text extracted and can be linked again; any other stays unlinked.
    relinkable = [item for item in orphans
                  if remote_hash(item) in needed and client.process_status(item["id"]) == "completed"]
    plan = plan_sync(files, remote, relinkable)
    updated = set(plan["updated"])
    relinked_ids = {item["id"] for _name, item in plan["relink"]}
    left = [item for item in orphans if item["id"] not in relinked_ids]
    differs = [{"page": name, "name": remote_name(item), "id": item["id"]} for name, item in plan["name_differs"]]
    summary.update(kb_id=kb_id, created=False, unchanged=len(plan["keep"]), relinked=0, reindexed=0,
                   own_user_known=bool(own_id), unlinked_left={"count": 0, "files": []},
                   name_differs={"count": len(differs), "files": differs})
    if differs:
        log(f"{len(differs)} file(s) keep a name that differs from their page's; the job never renames: "
            + ", ".join(f"{entry['name']} ({entry['page']})" for entry in differs))

    def leave_unlinked(name, file_id):
        summary["unlinked_left"]["files"].append({"name": name, "id": file_id})
        summary["unlinked_left"]["count"] += 1

    for item in sorted(left, key=lambda item: (remote_name(item), item["id"])):
        leave_unlinked(remote_name(item), item["id"])
    if left:
        log(f"{len(left)} upload(s) of this job are not linked; an admin may delete them: "
            + ", ".join(sorted(remote_name(item) for item in left)))

    def count_new(name):
        summary["updated" if name in updated else "added"] += 1
        log(f"{'updated' if name in updated else 'added'} {name}")

    if dry_run:
        if not kb_id:
            print(f"PLAN create Knowledge base {kb_name!r}")
        for item in plan["remove"]:
            print(f"PLAN unlink {remote_name(item)} ({item['id']})")
        for item in plan["reindex"]:
            print(f"PLAN reindex {remote_name(item)} ({item['id']})")
        for name, item in plan["relink"]:
            print(f"PLAN relink {name} ({item['id']})")
        for name in plan["upload"]:
            print(f"PLAN {'update' if name in updated else 'add'} {name}")
        new = [*plan["upload"], *(name for name, _item in plan["relink"])]
        summary.update(added=len(new) - len(updated), updated=len(updated), relinked=len(plan["relink"]),
                       reindexed=len(plan["reindex"]),
                       removed=sum(1 for item in plan["remove"] if remote_name(item) not in updated))
        return
    if not kb_id:
        created = client.create_knowledge(kb_name)
        kb_id = created.get("id") if isinstance(created, dict) else None
        if not isinstance(kb_id, str) or not kb_id:
            raise SyncError(f"creating Knowledge base {kb_name!r}: no id in the response")
        summary.update(kb_id=kb_id, created=True)
        log(f"created Knowledge base {kb_name!r} ({kb_id})")

    # Removals come first, so a page whose old and new files index the same text never meets
    # DUPLICATE_CONTENT (retrieval.py:1437-1441) and one failed run cannot block the next.
    for item in plan["remove"]:
        client.unlink_file(kb_id, item["id"])
        if ours(item, kb_name, own_id):
            leave_unlinked(remote_name(item), item["id"])
        if remote_name(item) not in updated:
            summary["removed"] += 1
        log(f"removed {remote_name(item)}")
    for item in plan["reindex"]:
        client.reindex_file(kb_id, item["id"])
        summary["reindexed"] += 1
        log(f"reindexed {remote_name(item)}: a removed file had the same text")
    for name, item in plan["relink"]:
        try:
            client.add_file(kb_id, item["id"])
        except SyncError:
            leave_unlinked(remote_name(item), item["id"])
            raise
        summary["relinked"] += 1
        count_new(name)
    for name in plan["upload"]:
        data, entry = files[name]
        metadata = {"owner": OWNER, "kb": kb_name, "source": entry["source_url"], "sha256": entry["sha256"]}
        file_id, status = client.upload(name, data, metadata)
        if status != "completed":
            leave_unlinked(name, file_id)
            raise SyncError(f"upload of {name}: processing status is {status!r}, not 'completed'")
        try:
            client.add_file(kb_id, file_id)
        except SyncError:
            leave_unlinked(name, file_id)
            raise
        count_new(name)


def read_token(path):
    try:
        token = Path(path).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise SyncError(f"cannot read the token file {path}: {error.strerror}") from None
    if not token:
        raise SyncError(f"the token file {path} is empty")
    return token


def source_heads(manifest):
    sources = manifest.get("sources", {})
    wiki, site = sources.get("wiki", {}), sources.get("site", {})
    return {"wiki_url": wiki.get("url"), "wiki_commit": wiki.get("commit"), "site_url": site.get("url"),
            "site_fetched_at": site.get("fetched_at")}


def do_sync(args, bundle):
    base_url = args.base_url or os.environ.get("OWUI_BASE_URL")
    if not base_url:
        raise SyncError("no Open WebUI base URL: pass --base-url or set OWUI_BASE_URL")
    manifest, files = load_bundle(bundle)
    summary = {"ok": False, "kb": args.kb, "kb_id": None, "created": False, "dry_run": args.dry_run, "added": 0,
               "updated": 0, "removed": 0, "unchanged": 0, "files": len(files), "sources": source_heads(manifest)}
    client = OpenWebUI(base_url, read_token(args.token_file), args.timeout)
    try:
        sync(client, files, args.kb, args.dry_run, summary)
        summary["ok"] = True
    except SyncError as error:
        summary["error"] = client.redact(str(error))
        raise SyncError(summary["error"]) from None
    except Exception as error:  # fail closed: a bug or an unexpected answer still ends in the JSON summary
        summary["error"] = client.redact(f"internal error: {type(error).__name__}: {error}")
        raise SyncError(summary["error"]) from None
    finally:
        print(json.dumps(summary, sort_keys=True), flush=True)
        args.reported = True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="owui-doc-sync", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def source_args(p):
        p.add_argument("--wiki-url", default=DEFAULT_WIKI_URL, help="git URL of the wiki (default: %(default)s)")
        p.add_argument("--site-url", default=DEFAULT_SITE_URL, help="base URL of the site (default: %(default)s)")

    def sync_args(p):
        p.add_argument("--base-url", help="Open WebUI base URL (default: $OWUI_BASE_URL)")
        p.add_argument("--token-file", default=DEFAULT_TOKEN_FILE, help="API token file (default: %(default)s)")
        p.add_argument("--kb", default=DEFAULT_KB, help="Knowledge base name (default: %(default)s)")
        p.add_argument("--dry-run", action="store_true", help="print the plan and write nothing")

    def common_args(p):
        p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                       help="network timeout in seconds (default: %(default)s)")

    for name in ("build", "fetch"):
        p = sub.add_parser(name, help="fetch the sources and write a bundle folder")
        p.add_argument("--out", required=True,
                       help="bundle folder to write (new, empty, or replaced if it holds exactly a bundle)")
        source_args(p)
        common_args(p)
    p = sub.add_parser("sync", help="sync a bundle folder into the Knowledge base")
    p.add_argument("--bundle", required=True, help="bundle folder written by build")
    sync_args(p)
    common_args(p)
    p = sub.add_parser("run", help="build into a temporary folder, then sync")
    source_args(p)
    sync_args(p)
    common_args(p)
    args = parser.parse_args(argv)
    args.reported = False
    try:
        if args.command in ("build", "fetch"):
            manifest = build(args.out, args.wiki_url, args.site_url, args.timeout)
            print(json.dumps({"ok": True, "bundle": str(args.out), "files": len(manifest["files"]),
                              "sources": source_heads(manifest)}, sort_keys=True), flush=True)
        elif args.command == "sync":
            do_sync(args, args.bundle)
        else:
            with tempfile.TemporaryDirectory(prefix="owui-doc-sync-") as workdir:
                bundle = Path(workdir) / "bundle"
                build(bundle, args.wiki_url, args.site_url, args.timeout)
                do_sync(args, bundle)
    except Exception as error:  # fail closed: any failure ends in the JSON summary and a non-zero exit, no traceback
        message = str(error) if isinstance(error, SyncError) else f"internal error: {type(error).__name__}: {error}"
        log(f"error: {message}")
        if not args.reported:
            print(json.dumps({"ok": False, "error": message}, sort_keys=True), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
