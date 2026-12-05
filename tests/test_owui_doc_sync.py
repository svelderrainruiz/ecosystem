"""ecosystem#64: tools/owui_doc_sync.py, the owui-doc-sync job of SYS-REQ-041 and SYS-REQ-042. The wiki is a git
repository made in a temporary folder, the site is served by http.server on 127.0.0.1, and Open WebUI is a fake that
implements the Knowledge and Files endpoints of Open WebUI 0.13.4 that the job uses. No test uses the network."""
import contextlib
import email.parser
import email.policy
import hashlib
import html
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "tok-SECRET-0123456789"
# JSON that parses to something other than an object, or does not parse.
BAD_JSON = {"array": b"[]", "string": b'"x"', "number": b"1", "null": b"null", "invalid UTF-8": b'{"a": "\xff"}',
            "too deeply nested": b"[" * 100000 + b"]" * 100000}
GIT = shutil.which("git")


def load_script():
    spec = importlib.util.spec_from_file_location("owui_doc_sync", ROOT / "tools" / "owui_doc_sync.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ods = load_script()


def git(cwd, *args):
    subprocess.run([GIT, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                    *args], cwd=cwd, check=True, capture_output=True)


class Server:
    def __init__(self, handler):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = False
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()


class QuietFiles(SimpleHTTPRequestHandler):
    authorized = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Authorization") is not None:
            QuietFiles.authorized.append(self.path)
        super().do_GET()


def recording_handler(routes, log):
    """A server that logs (method, path, Authorization) and answers routes[path without the query] = (code, location
    or JSON body)."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            log.append((self.command, self.path, self.headers.get("Authorization")))
            code, value = routes.get(urllib.parse.urlsplit(self.path).path, (404, {"detail": "not found"}))
            data = b"" if 300 <= code < 400 else json.dumps(value).encode()
            self.send_response(code)
            if 300 <= code < 400:
                self.send_header("Location", value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = answer

    return Handler


class FakeOpenWebUI:
    """State and request log of a fake Open WebUI 0.13.4: GET /api/v1/auths/, GET /api/v1/users/user/status,
    GET /api/v1/knowledge/, POST /api/v1/knowledge/create, GET /api/v1/knowledge/{id}/files,
    POST /api/v1/knowledge/{id}/file/add, /file/update and /file/remove?delete_file=false, POST and GET /api/v1/files/,
    and GET /api/v1/files/{id}/process/status. It has no route that deletes or renames a file object, records every
    rename request in `renames` (never cleared), and refuses delete_file=true. Each Knowledge base keeps the ids of
    the files indexed in its vectors: removing a file drops every vector with that file's text hash
    (knowledge.py:1751-1755)."""

    PAGE = 2
    KB_PAGE = 30  # routers/knowledge.py:65 PAGE_ITEM_COUNT

    def __init__(self):
        self.kbs = {}
        self.files = {}
        self.requests = []
        self.renames = []
        self.fail = None
        self.raw = None
        self.external = []
        self.api_key = False
        self.user_id = "u1"
        self.status_enabled = True
        self.lock = threading.Lock()

    def add_kb(self, name):
        kb_id = str(uuid.uuid4())
        self.kbs[kb_id] = {"id": kb_id, "name": name, "description": "", "files": [], "indexed": []}
        return kb_id

    def add_file(self, kb_id, name, data, metadata=None, user_id=None):
        file_id = str(uuid.uuid4())
        self.files[file_id] = {"id": file_id, "user_id": user_id or self.user_id,
                               "hash": hashlib.sha256(data).hexdigest(), "filename": name,
                               "content": data, "data": {"status": "completed"},
                               "meta": {"name": name, "size": len(data), "file_hash": hashlib.sha256(data).hexdigest(),
                                        "data": metadata or {}}}
        if kb_id:
            self.kbs[kb_id]["files"].append(file_id)
            self.kbs[kb_id]["indexed"].append(file_id)
        return file_id

    def add_external(self, name):
        """A store of an external knowledge connection, listed like 0.13.4's virtual Knowledge base
        (retrieval/external.py:520-540)."""
        self.external.append({"id": f"ext:conn{len(self.external)}:{name}", "user_id": "", "name": name,
                              "description": "", "meta": {"source": "external", "read_only": True}})

    def kb_by_name(self, name):
        return next(kb for kb in self.kbs.values() if kb["name"] == name)

    def kb_contents(self, name):
        kb = self.kb_by_name(name)
        return {self.files[f]["meta"]["name"]: self.files[f]["content"] for f in kb["files"]}

    def handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_any(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                url = urllib.parse.urlsplit(self.path)
                query = dict(urllib.parse.parse_qsl(url.query))
                with fake.lock:
                    fake.requests.append((method, self.path))
                    if url.path.rstrip("/").endswith("/rename"):
                        fake.renames.append((method, self.path))
                    if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                        return self.reply(401, {"detail": "Not authenticated"})
                    if fake.fail and fake.fail(method, url.path):
                        return self.reply(500, {"detail": f"boom {self.headers.get('Authorization')}"})
                    raw = fake.raw(method, url.path, query) if fake.raw else None
                    if raw is None:
                        code, result = fake.route(method, url.path, query, body, self.headers)
                if raw is not None:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.reply(code, result)

            def do_GET(self):
                self.handle_any("GET")

            def do_POST(self):
                self.handle_any("POST")

        return Handler

    def page(self, items, query):
        page = int(query.get("page", 1))
        return {"items": items[(page - 1) * self.PAGE: page * self.PAGE], "total": len(items)}

    def public(self, file_id):
        item = self.files[file_id]
        return {k: item[k] for k in ("id", "user_id", "hash", "filename", "data", "meta")}

    def route(self, method, path, query, body, headers):
        parts = path.strip("/").split("/")[2:]
        if method == "GET" and path == "/api/v1/auths/":
            if self.api_key:
                return 403, {"detail": "A human session is required."}
            return 200, {"token": TOKEN, "token_type": "Bearer", "id": self.user_id, "name": "t", "role": "admin"}
        if method == "GET" and path == "/api/v1/users/user/status":
            if not self.status_enabled:
                return 403, {"detail": "action prohibited"}
            return 200, {"id": self.user_id, "email": "t@example.invalid", "name": "t", "role": "admin"}
        if method == "GET" and path == "/api/v1/knowledge/":
            # models/knowledge.py:374-383: the database page, plus the external stores on page 1 only, counted in
            # that page's total alone.
            listed = [{"user_id": self.user_id, **{k: kb[k] for k in ("id", "name", "description")}, "meta": None}
                      for kb in self.kbs.values()]
            page = int(query.get("page", 1))
            result = {"items": listed[(page - 1) * self.KB_PAGE: page * self.KB_PAGE], "total": len(listed)}
            if page == 1:
                result["items"] += self.external
                result["total"] += len(self.external)
            return 200, result
        if method == "POST" and path == "/api/v1/knowledge/create":
            form = json.loads(body)
            kb_id = self.add_kb(form["name"])
            return 200, {"id": kb_id, "name": form["name"], "description": form["description"]}
        if method == "POST" and path == "/api/v1/files/":
            if query.get("process") != "true" or query.get("process_in_background") != "false":
                return 400, {"detail": "expected synchronous processing"}
            message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            fields = {part.get_param("name", header="content-disposition"): part for part in message.iter_parts()}
            upload = fields["file"]
            file_id = self.add_file(None, upload.get_filename(), upload.get_payload(decode=True),
                                    json.loads(fields["metadata"].get_payload(decode=True)))
            return 200, {"status": True, **self.public(file_id)}
        if method == "GET" and path == "/api/v1/files/":
            return 200, self.page([self.public(f) for f in self.files], query)
        if parts[:1] == ["files"] and len(parts) >= 2:
            file_id = parts[1]
            if file_id not in self.files:
                return 404, {"detail": "not found"}
            if method == "GET" and parts[2:] == ["process", "status"]:
                return 200, {"status": self.files[file_id]["data"]["status"]}
        if parts[:1] == ["knowledge"] and len(parts) >= 3 and parts[1] in self.kbs:
            kb = self.kbs[parts[1]]
            if method == "GET" and parts[2:] == ["files"]:
                return 200, self.page([self.public(f) for f in kb["files"]], query)
            form = json.loads(body or b"{}")
            if method == "POST" and parts[2:] == ["file", "add"]:
                if form["file_id"] not in self.files:
                    return 400, {"detail": "not found"}
                # knowledge.py:1560-1591: link, then index; a failed index unlinks a file it just linked.
                linked = form["file_id"] not in kb["files"]
                if linked:
                    kb["files"].append(form["file_id"])
                if not self.index(kb, form["file_id"]):
                    if linked:
                        kb["files"].remove(form["file_id"])
                    return 400, {"detail": self.DUPLICATE}
                return 200, {"id": kb["id"], "files": [self.public(form["file_id"])]}
            if method == "POST" and parts[2:] == ["file", "update"]:
                if form["file_id"] not in kb["files"]:
                    return 400, {"detail": "not found"}
                # knowledge.py:1662-1676: drop the file's own vectors, then index it again.
                kb["indexed"] = [f for f in kb["indexed"] if f != form["file_id"]]
                if not self.index(kb, form["file_id"]):
                    return 400, {"detail": self.DUPLICATE}
                return 200, {"id": kb["id"], "files": [self.public(form["file_id"])]}
            if method == "POST" and parts[2:] == ["file", "remove"]:
                if form["file_id"] not in kb["files"]:
                    return 400, {"detail": "not found"}
                if query.get("delete_file") != "false":
                    return 400, {"detail": "the job must never delete a file object"}
                kb["files"].remove(form["file_id"])
                text_hash = self.files[form["file_id"]]["hash"]
                kb["indexed"] = [f for f in kb["indexed"]
                                 if f != form["file_id"] and self.files[f]["hash"] != text_hash]
                return 200, {"id": kb["id"], "files": []}
        return 404, {"detail": f"no route {method} {path}"}

    DUPLICATE = "Duplicate content detected. Please provide unique content to proceed."  # constants.py:112

    def index(self, kb, file_id):
        """process_file into the Knowledge base's vectors: refused when another file's vectors there carry the same
        extracted-text hash, file.hash (retrieval.py:1390-1408, 1437-1441, 1817), not the upload's meta.file_hash."""
        text_hash = self.files[file_id]["hash"]
        if any(f != file_id and self.files[f]["hash"] == text_hash for f in kb["indexed"]):
            return False
        if file_id not in kb["indexed"]:
            kb["indexed"].append(file_id)
        return True

    def edit_content(self, file_id, data):
        """For test set-up: an edit in the UI, like files.py:750-805. It changes the text and file.hash and
        re-indexes the file in every Knowledge base that links it; meta (file_hash and the client's data) stays."""
        self.files[file_id].update(content=data, hash=hashlib.sha256(data).hexdigest())

    def delete(self, file_id):
        """For test set-up: like files.py:1052-1069, deleting a file also unlinks it from every Knowledge base."""
        for kb in self.kbs.values():
            for field in ("files", "indexed"):
                if file_id in kb[field]:
                    kb[field].remove(file_id)
        del self.files[file_id]


SITE_PAGES = {
    "": "<html><head><title>Home | Site</title><script>var x = 'SCRIPT-TEXT';</script><style>.a{}</style></head>"
        "<body><header><a href='/ecosystem-site/'>HEADER-TEXT</a></header><nav><a href='a/'>NAV-TEXT</a></nav>"
        "<main><h1>Welcome</h1><p>Hello <b>site</b> &amp; friends.</p><ul><li>one</li><li>two</li></ul>"
        "<pre><code>line 1\n  line 2</code></pre></main><footer>FOOTER-TEXT</footer></body></html>",
    "a/": "<html><head><title>A</title></head><body><main><h2>Page A</h2><p>Alpha text.</p>"
          "<pre><code><div class='ec-line'>x = 1</div><div class='ec-line'>  y = 2</div></code></pre>"
          "<a href='../b/'>to b</a></main></body></html>",
    "b/": "<html><head><title>B</title></head><body><main><p>Beta text.</p>"
          "<div><a class='sl-link-button' href='../'>Install</a> <a class='sl-link-button' href='../a/'>Read</a>"
          "<a href='../a/'><span>Disagree?</span></a></div><p><a href='../'>Own line</a></p></main></body></html>",
}


class Fixture:
    """A wiki repository, a site served on 127.0.0.1 and a fake Open WebUI, all closed by close()."""

    def __init__(self, sitemap=True):
        self.tmp = tempfile.TemporaryDirectory(prefix="ods-test-")
        base = Path(self.tmp.name)
        self.wiki = base / "ecosystem.wiki.git"
        self.wiki.mkdir()
        git(self.wiki, "init", "-q", "-b", "master")
        (self.wiki / "Home.md").write_text("# Home\n\nWelcome to the wiki.\n", encoding="utf-8")
        (self.wiki / "Second-Page.md").write_text("Second page.\n", encoding="utf-8")
        (self.wiki / "_Sidebar.md").write_text("* [Home](Home)\n", encoding="utf-8")
        (self.wiki / "logo.png").write_bytes(b"\x89PNG")
        (self.wiki / "tests").mkdir()
        (self.wiki / "tests" / "INST-TC-001.md").write_text("Test case 1.\n", encoding="utf-8")
        self.commit("initial")
        self.site_root = base / "site"
        self.site = self.site_root / "ecosystem-site"
        self.site.mkdir(parents=True)
        self.site_server = Server(partial(QuietFiles, directory=str(self.site_root)))
        self.site_url = f"{self.site_server.url}/ecosystem-site/"
        self.site_pages = dict(SITE_PAGES)
        self.sitemap = sitemap
        self.write_site()
        self.owui = FakeOpenWebUI()
        self.owui_server = Server(self.owui.handler())
        self.token_file = base / "token"
        self.token_file.write_text(TOKEN + "\n", encoding="utf-8")
        self.bundle = base / "bundle"

    def commit(self, message):
        git(self.wiki, "add", "-A")
        git(self.wiki, "commit", "-q", "-m", message)

    def head(self):
        return subprocess.run([GIT, "rev-parse", "HEAD"], cwd=self.wiki, check=True, capture_output=True,
                              text=True).stdout.strip()

    def write_site(self):
        if self.site.exists():
            shutil.rmtree(self.site)
        self.site.mkdir()
        for rel, markup in self.site_pages.items():
            folder = self.site / rel
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(markup, encoding="utf-8")
        if self.sitemap:
            (self.site / "sitemap-index.xml").write_text(
                '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
                f"<loc>{self.site_url}sitemap-0.xml</loc></sitemap></sitemapindex>", encoding="utf-8")
            urls = "".join(f"<url><loc>{self.site_url}{rel}</loc></url>" for rel in self.site_pages)
            (self.site / "sitemap-0.xml").write_text(
                '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                f"{urls}<url><loc>https://elsewhere.invalid/x/</loc></url></urlset>", encoding="utf-8")

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ods.main([str(a) for a in argv])
        return code, out.getvalue(), err.getvalue()

    def build(self):
        code, out, err = self.run("build", "--out", self.bundle, "--wiki-url", self.wiki, "--site-url",
                                  self.site_url, "--timeout", 10)
        if code != 0:
            raise AssertionError(f"build failed: {out}{err}")
        return json.loads((self.bundle / "manifest.json").read_text(encoding="utf-8"))

    def sync(self, *extra):
        code, out, err = self.run("sync", "--bundle", self.bundle, "--base-url", self.owui_server.url,
                                  "--token-file", self.token_file, "--timeout", 10, *extra)
        summary = json.loads(out.strip().splitlines()[-1])
        return code, summary, out + err

    def close(self):
        self.site_server.close()
        self.owui_server.close()
        self.tmp.cleanup()


@unittest.skipUnless(GIT, "git is not on PATH")
class TestOwuiDocSync(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)
        QuietFiles.authorized.clear()
        self.addCleanup(lambda: self.assertEqual(QuietFiles.authorized, [], "the site must never get the token"))
        self.addCleanup(lambda: self.assertEqual(self.fx.owui.renames, [], "the job must never rename a file"))

    def test_build_traces_every_file_to_one_source_page(self):
        manifest = self.fx.build()
        files = {e["name"]: e for e in manifest["files"]}
        on_disk = {p.name for p in self.fx.bundle.iterdir()} - {"manifest.json"}
        self.assertEqual(on_disk, set(files))
        wiki_base = str(self.fx.wiki)[: -len(".wiki.git")] + "/wiki/"
        expected = {wiki_base + "Home", wiki_base + "Second-Page", wiki_base + "INST-TC-001",
                    *(self.fx.site_url + rel for rel in SITE_PAGES)}
        self.assertEqual(sorted(e["source_url"] for e in files.values()), sorted(expected))
        head = self.fx.head()
        for name, entry in files.items():
            data = (self.fx.bundle / name).read_bytes()
            self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
            self.assertTrue(data.startswith(f"Source: {entry['source_url']}\n\n".encode()))
            if entry["source_type"] == "wiki":
                self.assertEqual(entry["wiki_commit"], head)
            else:
                self.assertEqual(entry["source_type"], "site")
                self.assertTrue(entry["fetched_at"])
        self.assertEqual(manifest["sources"]["wiki"]["commit"], head)
        self.assertEqual(manifest["sources"]["site"]["discovery"], "sitemap:sitemap-index.xml")
        home = (self.fx.bundle / "site_index.md").read_text(encoding="utf-8")
        for dropped in ("SCRIPT-TEXT", "HEADER-TEXT", "NAV-TEXT", "FOOTER-TEXT"):
            self.assertNotIn(dropped, home)
        self.assertIn("# Welcome\n\nHello site & friends.\n\n- one\n- two\n\n```\nline 1\n  line 2\n```\n", home)
        page_b = (self.fx.bundle / "site_b.md").read_text(encoding="utf-8")
        self.assertIn("Beta text.\n\nInstall · Read · Disagree?\n\nOwn line\n", page_b)
        page_a = (self.fx.bundle / "site_a.md").read_text(encoding="utf-8")
        self.assertIn("## Page A\n\nAlpha text.\n\n```\nx = 1\n  y = 2\n```\n\nto b\n", page_a)

    def test_build_is_deterministic(self):
        self.fx.build()
        first = {p.name: p.read_bytes() for p in self.fx.bundle.glob("*.md")}
        self.fx.build()
        self.assertEqual({p.name: p.read_bytes() for p in self.fx.bundle.glob("*.md")}, first)

    def test_build_crawls_when_the_site_has_no_sitemap(self):
        self.fx.sitemap = False
        self.fx.write_site()
        manifest = self.fx.build()
        self.assertEqual(manifest["sources"]["site"]["discovery"], "crawl")
        site = sorted(e["source_url"] for e in manifest["files"] if e["source_type"] == "site")
        self.assertEqual(site, sorted(self.fx.site_url + rel for rel in SITE_PAGES))

    def assert_symlinked_page_skipped(self, secret):
        manifest = self.fx.build()
        self.assertNotIn("wiki_Leak.md", {e["name"] for e in manifest["files"]})
        for page in self.fx.bundle.iterdir():
            self.assertNotIn(secret, page.read_text(encoding="utf-8"))
        _code, out, err = self.fx.run("build", "--out", self.fx.bundle, "--wiki-url", self.fx.wiki, "--site-url",
                                      self.fx.site_url, "--timeout", 10)
        self.assertIn("skipped wiki path Leak.md", err)
        self.assertNotIn(secret, out + err)

    def test_build_skips_a_symlinked_wiki_page(self):
        secret = "SECRET-OUTSIDE-THE-WIKI"
        target = Path(self.fx.tmp.name) / "outside.token"
        target.write_text(secret + "\n", encoding="utf-8")
        try:
            os.symlink(target, self.fx.wiki / "Leak.md")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"os.symlink is unavailable: {error}")
        self.fx.commit("add a symlinked page")
        self.assert_symlinked_page_skipped(secret)

    def test_build_skips_a_page_git_records_as_a_symlink(self):
        # Works without os.symlink: the index entry alone makes Leak.md a symlink (mode 120000).
        secret = "outside.token"
        blob = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=self.fx.wiki, input=f"../{secret}",
                              check=True, capture_output=True, text=True).stdout.strip()
        git(self.fx.wiki, "update-index", "--add", "--cacheinfo", f"120000,{blob},Leak.md")
        git(self.fx.wiki, "commit", "-q", "-m", "add a symlink entry")
        self.assert_symlinked_page_skipped(secret)

    def test_build_allows_only_regular_files_with_non_ascii_names(self):
        # A cp1252-decoded listing garbles these names; the allow-list must still drop the link and keep the page.
        (self.fx.wiki / "Café-Ñote.md").write_text("Non-ASCII regular page.\n", encoding="utf-8")
        self.fx.commit("add a non-ASCII page")
        secret = "/etc/owui-commander.token"
        blob = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=self.fx.wiki, input=secret,
                              check=True, capture_output=True, text=True).stdout.strip()
        git(self.fx.wiki, "update-index", "--add", "--cacheinfo", f"120000,{blob},Ünï.md")
        git(self.fx.wiki, "commit", "-q", "-m", "add a non-ASCII symlink entry")
        code, out, err = self.fx.run("build", "--out", self.fx.bundle, "--wiki-url", self.fx.wiki, "--site-url",
                                     self.fx.site_url, "--timeout", 10)
        self.assertEqual(code, 0, out + err)
        manifest = json.loads((self.fx.bundle / "manifest.json").read_text(encoding="utf-8"))
        wiki_paths = sorted(e["wiki_path"] for e in manifest["files"] if e["source_type"] == "wiki")
        self.assertEqual(wiki_paths, ["Café-Ñote.md", "Home.md", "Second-Page.md", "tests/INST-TC-001.md"])
        self.assertIn("Non-ASCII regular page.", (self.fx.bundle / "wiki_Caf_-_ote.md").read_text(encoding="utf-8"))
        for page in self.fx.bundle.iterdir():
            self.assertNotIn(secret, page.read_text(encoding="utf-8"))
        self.assertIn("skipped wiki path Ünï.md", err)
        self.assertNotIn(secret, out + err)

    def test_outside_clone_checks_symlinks_and_resolved_containment(self):
        root = Path(self.fx.tmp.name).resolve() / "clone"

        class FakePath:
            def __init__(self, resolved, link=False):
                self.resolved, self.link = resolved, link

            def is_symlink(self):
                return self.link

            def resolve(self):
                return self.resolved

        self.assertFalse(ods.outside_clone(FakePath(root / "Home.md"), root))
        self.assertTrue(ods.outside_clone(FakePath(root / "Home.md", link=True), root))
        self.assertTrue(ods.outside_clone(FakePath(root.parent / "outside.token"), root))
        self.assertTrue(ods.outside_clone(FakePath(root.parent / "clone-sibling" / "x.md"), root))

    def test_build_refuses_to_replace_a_folder_it_did_not_write(self):
        self.fx.bundle.mkdir()
        foreign = {"manifest.json": '{"schema": "owui-doc-sync/bundle@1", "files": []}\n', "keep.txt": "mine\n"}
        for name, text in foreign.items():
            (self.fx.bundle / name).write_text(text, encoding="utf-8")
        for manifest in (foreign["manifest.json"], "not json", '{"generator": "something-else"}'):
            (self.fx.bundle / "manifest.json").write_text(manifest, encoding="utf-8")
            code, out, _err = self.fx.run("build", "--out", self.fx.bundle, "--wiki-url", self.fx.wiki,
                                          "--site-url", self.fx.site_url, "--timeout", 10)
            self.assertEqual(code, 1)
            self.assertIn("refusing to replace it", out)
            self.assertEqual(sorted(p.name for p in self.fx.bundle.iterdir()), ["keep.txt", "manifest.json"])
            self.assertEqual((self.fx.bundle / "manifest.json").read_text(encoding="utf-8"), manifest)

    def test_build_refuses_an_output_it_would_delete_unsafely(self):
        self.fx.build()
        parent = self.fx.bundle.parent

        def snapshot():
            return {str(p.relative_to(parent)): p.read_bytes() if p.is_file() else None for p in parent.rglob("*")
                    if "bundle" in p.parts[len(parent.parts)] or p.name.startswith(".owui")}

        before = snapshot()
        args = ["--wiki-url", self.fx.wiki, "--site-url", self.fx.site_url, "--timeout", 10]
        with contextlib.chdir(self.fx.bundle):
            for out in (".", "..", str(self.fx.bundle), Path(self.fx.bundle.anchor)):
                with self.subTest(out=out):
                    code, stdout, err = self.fx.run("build", "--out", out, *args)
                    self.assertEqual(code, 1, stdout + err)
                    self.assertIn("refusing", stdout)
                    self.assertEqual(snapshot(), before)
        (parent / "repo" / ".git").mkdir(parents=True)
        code, stdout, _err = self.fx.run("build", "--out", parent / "repo", *args)
        self.assertEqual((code, (parent / "repo" / ".git").is_dir()), (1, True))
        self.assertIn("git work tree", stdout)
        (self.fx.bundle / "mine.txt").write_text("not part of the bundle\n", encoding="utf-8")
        (self.fx.bundle / "sub").mkdir()
        for extra in ("mine.txt", "sub"):
            code, stdout, _err = self.fx.run("build", "--out", self.fx.bundle, *args)
            self.assertEqual(code, 1)
            self.assertIn("not exactly a bundle", stdout)
            self.assertTrue((self.fx.bundle / extra).exists())
            (self.fx.bundle / extra).unlink() if extra == "mine.txt" else (self.fx.bundle / extra).rmdir()
        self.assertEqual(snapshot(), before)
        self.fx.build()
        with self.assertRaisesRegex(ods.SyncError, "filesystem root"):
            ods.check_out(Path(parent.anchor))

    def test_build_stages_in_a_unique_folder_and_leaves_siblings_alone(self):
        partial = self.fx.bundle.with_name(self.fx.bundle.name + ".partial")
        partial.mkdir()
        (partial / "x.md").write_text("someone else's\n", encoding="utf-8")
        manifest = self.fx.build()
        self.assertEqual(manifest["generator"], "owui-doc-sync")
        self.fx.build()
        self.assertEqual([p.name for p in partial.iterdir()], ["x.md"])
        self.assertEqual(sorted(p.name for p in self.fx.bundle.parent.iterdir() if p.name.startswith(".owui")), [])

    def test_single_line_pre_keeps_its_whitespace(self):
        _title, text = ods.html_to_text('<main><pre><code>  print("a  b")</code></pre></main>')
        self.assertEqual(text, '```\n  print("a  b")\n```\n')

    def test_blank_lines_collapse_only_outside_code_blocks(self):
        text = ods.normalise_text("Source: x\n\n\n\nprose\n\n\n\n```py\na\n\n\n\nb  \n```\n\n\n"
                                  "~~~~\n\n\n~~~\n\n\n~~~~\nend\n")
        self.assertEqual(text, "Source: x\n\nprose\n\n```py\na\n\n\n\nb  \n```\n\n~~~~\n\n\n~~~\n\n\n~~~~\nend\n")
        _title, text = ods.html_to_text("<main><p>p</p><pre><code>a\n\n\nb</code></pre><p>q</p></main>")
        self.assertEqual(text, "p\n\n```\na\n\n\nb\n```\n\nq\n")

    def test_code_blocks_are_kept_byte_for_byte(self):
        blocks = {
            "blank lines": "x = 1\n\n\n\ny = 2",
            "string whitespace": 's = "a  b   "\t\nt = "\tx\t\t"  \nu = "  "',
            "indentation": "    def f():\n\n\n        return  1\n\t\tdone",
            "fence inside": "```\n\n\n```  \n~~~\n````py",
        }
        for label, code in blocks.items():
            with self.subTest(label=label):
                markup = f"<main><p>a   b  </p>\n\n\n<pre><code>{html.escape(code)}</code></pre><p>c</p></main>"
                _title, text = ods.html_to_text(markup)
                fence = "`" * (max(map(len, re.findall("`+", code)), default=0) + 1 if "```" in code else 3)
                self.assertEqual(text, f"a b\n\n{fence}\n{code}\n{fence}\n\nc\n")
        _title, text = ods.html_to_text("<main><ul><li>item<pre><code>a\n\n\n\nb  \n\tc\t</code></pre></li>"
                                        "<li>next</li></ul></main>")
        self.assertEqual(text, "- item\n\n```\na\n\n\n\nb  \n\tc\t\n```\n\n- next\n")
        wiki = "- item\n\n  ```py\n  a  \n\n\n  b\t\n  ```py  \n  ```  \n\n\n\nprose  \n"
        self.assertEqual(ods.normalise_text(wiki), "- item\n\n  ```py\n  a  \n\n\n  b\t\n  ```py  \n  ```\n\nprose\n")
        self.assertEqual(ods.page_document("u", "```\nk = '  '  \n\n\n```"),
                         b"Source: u\n\n```\nk = '  '  \n\n\n```\n")

    def test_blank_lines_in_preformatted_code_survive_end_to_end(self):
        cases = {
            "<pre><code>\n\n\nx = 1\n\n\n\ny = 2\n\n\n</code></pre>": "\n\n\nx = 1\n\n\n\ny = 2\n\n",
            "<pre><code>\n\n\n</code></pre>": "\n\n",
            '<pre><code><span class="line">a</span>\n<span class="line"></span>\n<span class="line"></span>\n'
            '<span class="line">b</span></code></pre>': "a\n\n\nb",
            "<pre>a<br><br><br>b</pre>": "a\n\n\nb",
            "<pre>a<br/><br/>b</pre>": "a\n\nb",
            "<pre>a\n<br>b</pre>": "a\n\nb",
        }
        for markup, code in cases.items():
            with self.subTest(markup=markup):
                _title, text = ods.html_to_text(f"<main><p>p</p>\n\n\n{markup}<p>q</p></main>")
                self.assertEqual(ods.page_document("u", text), f"Source: u\n\np\n\n```\n{code}\n```\n\nq\n".encode())

    def test_crawl_follows_same_site_redirects_from_their_final_url(self):
        root = "/ecosystem-site/"
        pages = {root: '<main><a href="guide">g</a> <a href="guide/">g</a> <a href="old">o</a></main>',
                 root + "guide/": '<main>guide <a href="intro/">i</a></main>',
                 root + "guide/intro/": "<main>intro</main>", root + "new/": "<main>new</main>"}
        moved = {root + "guide": (301, root + "guide/"), root + "old": (302, "new/")}

        class Site(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                code, location = moved.get(self.path, (200 if self.path in pages else 404, None))
                body = b"" if location else pages.get(self.path, "").encode()
                self.send_response(code)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = Server(Site)
        self.addCleanup(server.close)
        site = server.url + root
        method, fetched = ods.fetch_site(site, 10)
        self.assertEqual(method, "crawl")
        self.assertEqual({name: record["source_url"] for name, _data, record in fetched},
                         {"site_index.md": site, "site_guide.md": site + "guide/",
                          "site_guide__intro.md": site + "guide/intro/", "site_new.md": site + "new/"})

    def test_site_redirects_stay_under_the_site(self):
        class Redirects(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                port = self.server.server_address[1]
                targets = {"/ecosystem-site/away": "https://elsewhere.invalid/ecosystem-site/x",
                           "/ecosystem-site/other-port": f"http://127.0.0.1:{port + 1}/ecosystem-site/x",
                           "/ecosystem-site/up": "/other/x", "/ecosystem-site/file": "file:///etc/hostname",
                           "/ecosystem-site/ftp": f"ftp://127.0.0.1:{port}/ecosystem-site/x",
                           "/ecosystem-site/enc": "/ecosystem-site/%2e%2e/other/x",
                           "/ecosystem-site/query": "/ecosystem-site/ok?x=1",
                           "/ecosystem-site/in": "/ecosystem-site/ok"}
                if self.path in targets:
                    self.send_response(302)
                    self.send_header("Location", targets[self.path])
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = b"<html><main>ok</main></html>"
                self.send_response(200 if self.path == "/ecosystem-site/ok" else 404)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = Server(Redirects)
        self.addCleanup(server.close)
        site = f"{server.url}/ecosystem-site/"
        self.assertEqual(ods.http_get(site + "in", 10, site)[0], 200)
        for path in ("away", "other-port", "up", "file", "ftp", "enc", "query"):
            with self.subTest(path=path), self.assertRaisesRegex(ods.SyncError, "refusing a redirect"):
                ods.http_get(site + path, 10, site)
        with self.assertRaisesRegex(ods.SyncError, "refusing to fetch"):
            ods.http_get("http://elsewhere.invalid/ecosystem-site/", 10, "http://elsewhere.invalid/ecosystem-site/")

    def test_api_client_refuses_a_cross_origin_redirect_and_sends_it_nothing(self):
        target_log, source_log = [], []
        target = Server(recording_handler({"/api/v1/knowledge/": (200, {"items": [], "total": 0})}, target_log))
        self.addCleanup(target.close)
        routes = {}
        source = Server(recording_handler(routes, source_log))
        self.addCleanup(source.close)
        routes.update({"/api/v1/knowledge/": (302, target.url + "/api/v1/knowledge/"),
                       "/api/v1/files/": (307, target.url + "/api/v1/files/")})
        client = ods.OpenWebUI(source.url, TOKEN, 10)
        for method, path in (("GET", "/api/v1/knowledge/"), ("POST", "/api/v1/files/")):
            with self.subTest(method=method), self.assertRaisesRegex(ods.SyncError, "refusing a redirect") as caught:
                client.request(method, path, {} if method == "POST" else None)
            self.assertNotIn(TOKEN, str(caught.exception))
        self.assertEqual(target_log, [])
        self.assertEqual(len(source_log), 2)
        self.fx.build()
        code, out, err = self.fx.run("sync", "--bundle", self.fx.bundle, "--base-url", source.url, "--token-file",
                                     self.fx.token_file, "--timeout", 10)
        self.assertEqual(code, 1)
        self.assertIn("refusing a redirect", out + err)
        self.assertNotIn(TOKEN, out + err)
        self.assertEqual(target_log, [])

    def test_api_client_refuses_a_scheme_downgrade_on_the_same_host(self):
        handler = ods.ApiRedirectHandler("https://owui.example.invalid")
        request = urllib.request.Request("https://owui.example.invalid/api/v1/knowledge/",
                                         headers={"Authorization": f"Bearer {TOKEN}"})
        for url in ("http://owui.example.invalid/api/v1/knowledge/", "http://owui.example.invalid:443/x",
                    "https://owui.example.invalid:8443/x", "https://other.example.invalid/x",
                    "ftp://owui.example.invalid/x"):
            fp = io.BytesIO()
            with self.subTest(url=url), self.assertRaisesRegex(ods.SyncError, "refusing a redirect"):
                handler.redirect_request(request, fp, 302, "Found", {}, url)
            self.assertTrue(fp.closed)
        followed = handler.redirect_request(request, io.BytesIO(), 307, "Temporary Redirect", {},
                                            "https://OWUI.example.invalid:443/api/v1/knowledge/")
        self.assertEqual(followed.get_header("Authorization"), f"Bearer {TOKEN}")
        self.assertEqual(ods.origin("http://Host.example"), ods.origin("HTTP://host.example:80/x"))

    def test_an_error_body_cut_inside_the_token_leaks_no_prefix(self):
        routes, log = {}, []
        server = Server(recording_handler(routes, log))
        self.addCleanup(server.close)
        client = ods.OpenWebUI(server.url, TOKEN, 10)
        prefixes = [TOKEN[:size] for size in range(4, len(TOKEN) + 1)]
        opening = len('{"detail": "')
        for start in range(ods.ERROR_DETAIL - len(TOKEN), ods.ERROR_DETAIL + 2):
            routes["/api/v1/knowledge/"] = (500, {"detail": "x" * (start - opening) + TOKEN + " tail"})
            with self.subTest(start=start), self.assertRaises(ods.SyncError) as caught:
                client.request("GET", "/api/v1/knowledge/")
            self.assertEqual([p for p in prefixes if p in str(caught.exception)], [])
        routes["/api/v1/knowledge/"] = (500, {"detail": "x" * (ods.ERROR_DETAIL - opening - 7) + TOKEN})
        self.fx.build()
        code, stdout, err = self.fx.run("sync", "--bundle", self.fx.bundle, "--base-url", server.url, "--token-file",
                                        self.fx.token_file, "--timeout", 10)
        summary = json.loads(stdout.strip().splitlines()[-1])
        self.assertEqual(code, 1)
        self.assertIn("***", summary["error"])
        self.assertEqual([p for p in prefixes if p in stdout + err], [])
        self.assertEqual(client.redact("a tok-SE"), "a ***")
        self.assertEqual(client.redact("a tok"), "a tok")

    def test_api_client_follows_a_same_origin_redirect_with_the_token(self):
        log = []
        routes = {"/api/v1/knowledge/": (307, "/api/v1/knowledge/moved"),
                  "/api/v1/knowledge/moved": (200, {"items": [], "total": 0})}
        server = Server(recording_handler(routes, log))
        self.addCleanup(server.close)
        self.assertEqual(ods.OpenWebUI(server.url, TOKEN, 10).request("GET", "/api/v1/knowledge/"),
                         {"items": [], "total": 0})
        self.assertEqual(log, [("GET", "/api/v1/knowledge/", f"Bearer {TOKEN}"),
                               ("GET", "/api/v1/knowledge/moved", f"Bearer {TOKEN}")])

    def test_under_site_refuses_encoded_traversal(self):
        site = "https://example.github.io/ecosystem-site/"
        for path in ("", "guide/", "guide/index.html", "a%20b/", "caf%C3%A9/", "v1.2/notes/"):
            with self.subTest(path=path):
                self.assertTrue(ods.under_site(site + path, site))
        for path in ("%2e%2e/other/index.html", "%2E%2E/other/", "..%2fother/", "%2e%2E%2fother/", "a%5cb",
                     "%252e%252e/other/", "%25252e%25252e/other/", "../other/", "./a/", "a/./b", "a/..", "%2e/a",
                     "a\\b", "a%00b", "a%2500b", "a/%2F/b", "a?q=1", "a?", "a#frag", "a#", "%ff/", "%25ff/"):
            with self.subTest(path=path):
                self.assertFalse(ods.under_site(site + path, site))
        for url in ("https://example.github.io/other/", "http://example.github.io/ecosystem-site/",
                    "https://evil.invalid/ecosystem-site/", "https://example.github.io/ecosystem-sitex/",
                    "https://example.github.io:444/ecosystem-site/", "//example.github.io/ecosystem-site/"):
            with self.subTest(url=url):
                self.assertFalse(ods.under_site(url, site))
        loopback = "http://127.0.0.1:9/ecosystem-site/"
        self.assertFalse(ods.under_site(loopback + "%2e%2e/x", loopback))

    def test_sync_refuses_an_empty_manifest(self):
        self.fx.build()
        manifest_path = self.fx.bundle / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for path in self.fx.bundle.glob("*.md"):
            path.unlink()
        for files in ([], None):
            manifest["files"] = files
            if files is None:
                del manifest["files"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            code, summary, output = self.fx.sync()
            self.assertEqual(code, 1)
            self.assertIn("refusing to sync an empty bundle", output)
        self.assertEqual(self.fx.owui.requests, [])

    def assert_failure_summary(self, code, summary, output):
        self.assertEqual(code, 1, output)
        self.assertIs(summary["ok"], False, output)
        self.assertTrue(summary["error"], output)
        self.assertNotIn("internal error", summary["error"], "the shape must be checked where the JSON is loaded")
        self.assertNotIn("Traceback", output)
        self.assertNotIn(TOKEN, output)

    def test_a_malformed_manifest_ends_in_the_failure_summary(self):
        self.fx.build()
        path = self.fx.bundle / "manifest.json"
        good = path.read_bytes()

        def changed(change):
            manifest = json.loads(good)
            change(manifest)
            return json.dumps(manifest).encode()

        cases = {**BAD_JSON,
                 "files not a list": changed(lambda m: m.update(files={"wiki_Home.md": {}})),
                 "an entry not an object": changed(lambda m: m["files"].__setitem__(0, "wiki_Home.md")),
                 "a name not a string": changed(lambda m: m["files"][0].update(name=["wiki_Home.md"])),
                 "a name with a newline": changed(lambda m: m["files"][0].update(name=m["files"][0]["name"] + "\n")),
                 "a sha256 not a string": changed(lambda m: m["files"][0].update(sha256=1)),
                 "a source_url not a string": changed(lambda m: m["files"][0].update(source_url={"u": 1})),
                 "sources not an object": changed(lambda m: m.update(sources=[])),
                 "a wiki commit not a string": changed(lambda m: m["sources"]["wiki"].update(commit=1))}
        for label, data in cases.items():
            with self.subTest(manifest=label):
                path.write_bytes(data)
                self.assert_failure_summary(*self.fx.sync())
                code, out, err = self.fx.run("build", "--out", self.fx.bundle, "--wiki-url", self.fx.wiki,
                                             "--site-url", self.fx.site_url, "--timeout", 10)
                self.assert_failure_summary(code, json.loads(out.strip().splitlines()[-1]), out + err)
                self.assertEqual(path.read_bytes(), data, "build must leave a folder it cannot verify alone")
        self.assertEqual(self.fx.owui.requests, [])

    def test_a_malformed_api_answer_ends_in_the_failure_summary(self):
        self.fx.build()
        kb_id = self.fx.owui.add_kb("ecosystem-public")
        self.fx.owui.add_file(kb_id, "x.md", b"x")
        state = json.dumps([self.fx.owui.kbs, self.fx.owui.files], default=lambda data: data.decode())
        # Fields the job reads, per list: a Knowledge base list, then the two file lists.
        lists = {"/api/v1/knowledge/": ("id", "user_id", "name"),
                 f"/api/v1/knowledge/{kb_id}/files": ("id", "user_id", "filename", "hash", "meta"),
                 "/api/v1/files/": ("id", "user_id", "filename", "hash", "meta")}

        def item(n, **change):
            return {"id": f"i{n}", "user_id": "u9", "name": f"n{n}", "filename": f"n{n}", "hash": None, "meta": None,
                    **change}

        shapes = {**BAD_JSON,
                  "no items and no total": {},
                  "no total": {"items": []},
                  "no items": {"total": 3},
                  "total true": {"items": [], "total": True},
                  "a total not a count": {"items": [item(1)], "total": "1"},
                  "a negative total": {"items": [], "total": -1},
                  "total higher than the items, one page": {"items": [], "total": 3},
                  "total higher than the items, pages": [{"items": [item(1)], "total": 3}, {"items": [], "total": 3}],
                  "total lower than the items": {"items": [item(1), item(2)], "total": 1},
                  "total changed between pages": [{"items": [item(1)], "total": 2}, {"items": [item(2)], "total": 3}],
                  "items not a list": {"items": "x", "total": 1},
                  "an item not an object": {"items": [1], "total": 1},
                  "an id not a string": {"items": [item(1, id=5)], "total": 1},
                  "meta not an object": {"items": [item(1, meta=[])], "total": 1},
                  "a meta name not a string": {"items": [item(1, meta={"name": ["n"]})], "total": 1},
                  "a hash not a string": {"items": [item(1, hash={})], "total": 1}}
        for path, fields in lists.items():
            cases = dict(shapes)
            for field in fields:
                missing = item(1)
                del missing[field]
                cases[f"an item without {field}"] = {"items": [missing], "total": 1}
            for label, shape in cases.items():
                if label in ("meta not an object", "a meta name not a string", "a hash not a string") \
                        and "name" in fields:
                    continue  # a Knowledge base record has no hash or meta the job reads
                with self.subTest(path=path, answer=label):
                    pages = [shape if isinstance(shape, bytes) else json.dumps(shape).encode()
                             for shape in (shape if isinstance(shape, list) else [shape])]
                    self.fx.owui.requests.clear()
                    kbs, files = json.loads(state)
                    for record in files.values():
                        record["content"] = record["content"].encode()
                    self.fx.owui.kbs, self.fx.owui.files = kbs, files
                    self.fx.owui.raw = lambda method, got, query, path=path, pages=pages: (
                        pages[min(int(query.get("page", 1)), len(pages)) - 1]
                        if method == "GET" and got == path else None)
                    self.assert_failure_summary(*self.fx.sync())
                    self.assertEqual(self.writes(), [])
                    self.assertEqual(len(self.fx.owui.kbs), 1)
        # An answer to a write: the processing status of a new upload.
        self.fx.owui.raw = lambda method, got, query: b"[]" if got.endswith("/process/status") else None
        self.fx.owui.kbs[kb_id]["files"].clear()
        code, summary, output = self.fx.sync()
        self.assert_failure_summary(code, summary, output)
        self.assertIn("process/status: response is not a JSON object", output)

    def test_sync_ignores_external_knowledge_bases_on_the_first_page(self):
        self.fx.build()
        for kbs in (2, 40):
            for virtual in (1, 2):
                with self.subTest(kbs=kbs, external=virtual):
                    plans = []
                    for external in (0, virtual):
                        self.fx.owui.kbs, self.fx.owui.files, self.fx.owui.external = {}, {}, []
                        for n in range(kbs - 1):
                            self.fx.owui.add_kb(f"other-{n}")
                        target = self.fx.owui.add_kb("ecosystem-public")  # the last: on page 2 when kbs is 40
                        for n in range(external):
                            self.fx.owui.add_external("ecosystem-public" if n == 0 else f"store-{n}")
                        code, summary, output = self.fx.sync("--dry-run")
                        self.assertEqual(code, 0, output)
                        self.assertEqual((summary["kb_id"], summary["created"]), (target, False))
                        self.assertEqual(summary["external_ignored"]["count"], external)
                        plans.append([line for line in output.splitlines() if line.startswith("PLAN ")])
                    self.assertTrue(plans[0])
                    self.assertEqual(plans[0], plans[1], "an external Knowledge base must not change the plan")
                    self.fx.owui.requests.clear()
                    code, summary, output = self.fx.sync()
                    self.assertEqual(code, 0, output)
                    self.assertEqual((summary["kb_id"], summary["created"]), (target, False))
                    self.assertEqual(summary["external_ignored"]["knowledge_bases"][0]["name"], "ecosystem-public")
                    self.assertEqual(len(self.fx.owui.kbs), kbs)
                    self.assertFalse([p for _m, p in self.fx.owui.requests if "ext:" in p])

    def test_an_empty_user_id_is_refused_unless_it_marks_a_first_page_external_store(self):
        self.fx.build()
        self.fx.owui.add_kb("ecosystem-public")
        mine = {"id": "k1", "user_id": "u1", "name": "ecosystem-public", "meta": None}
        store = {"id": "ext:c:s", "user_id": "", "name": "s", "meta": {"source": "external"}}
        cases = {"an external store on page 2": [{"items": [mine], "total": 2},
                                                 {"items": [store, dict(mine, id="k2", name="b")], "total": 2}],
                 "an empty user_id, meta.source local": [{"items": [dict(store, meta={"source": "local"})],
                                                          "total": 1}],
                 "an empty user_id, no meta": [{"items": [dict(store, meta=None)], "total": 1}],
                 "a missing user_id, meta.source external": [{"items": [{k: v for k, v in store.items()
                                                                         if k != "user_id"}], "total": 1}],
                 "an external store without a name": [{"items": [mine, dict(store, name=None)], "total": 2}],
                 "a total lower than the external stores": [{"items": [store], "total": 0}]}
        for label, pages in cases.items():
            with self.subTest(answer=label):
                bodies = [json.dumps(page).encode() for page in pages]
                self.fx.owui.requests.clear()
                self.fx.owui.raw = lambda method, got, query, bodies=bodies: (
                    bodies[min(int(query.get("page", 1)), len(bodies)) - 1]
                    if method == "GET" and got == "/api/v1/knowledge/" else None)
                self.assert_failure_summary(*self.fx.sync())
                self.assertEqual(self.writes(), [])
                self.assertEqual(len(self.fx.owui.kbs), 1)

    def test_build_fails_on_a_missing_page(self):
        shutil.rmtree(self.fx.site / "b")
        code, out, _err = self.fx.run("build", "--out", self.fx.bundle, "--wiki-url", self.fx.wiki, "--site-url",
                                      self.fx.site_url, "--timeout", 10)
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out.strip().splitlines()[-1])["ok"])

    def test_sync_creates_then_is_a_no_op_then_replaces_and_removes(self):
        other = self.fx.owui.add_kb("other-kb")
        other_file = self.fx.owui.add_file(other, "wiki_Home.md", b"private")
        other_before = json.dumps([self.fx.owui.kbs[other], self.fx.owui.files[other_file]], default=str)
        manifest = self.fx.build()

        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 0)
        self.assertTrue(summary["created"])
        self.assertEqual((summary["added"], summary["updated"], summary["removed"], summary["unchanged"]),
                         (len(manifest["files"]), 0, 0, 0))
        self.assertEqual(summary["sources"]["wiki_commit"], self.fx.head())
        expected = {e["name"]: (self.fx.bundle / e["name"]).read_bytes() for e in manifest["files"]}
        self.assertEqual(self.fx.owui.kb_contents("ecosystem-public"), expected)

        self.fx.owui.requests.clear()
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 0)
        self.assertFalse(summary["created"])
        self.assertEqual((summary["added"], summary["updated"], summary["removed"], summary["unchanged"]),
                         (0, 0, 0, len(manifest["files"])))
        self.assertEqual({m for m, _ in self.fx.owui.requests}, {"GET"})

        (self.fx.wiki / "Home.md").write_text("# Home\n\nChanged.\n", encoding="utf-8")
        (self.fx.wiki / "Second-Page.md").unlink()
        self.fx.commit("change Home, remove Second-Page")
        del self.fx.site_pages["b/"]
        self.fx.write_site()
        self.fx.build()
        old_home = next(f for f, v in self.fx.owui.files.items() if v["meta"]["name"] == "wiki_Home.md"
                        and f != other_file)
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 0)
        self.assertEqual((summary["added"], summary["updated"], summary["removed"]), (0, 1, 2))
        contents = self.fx.owui.kb_contents("ecosystem-public")
        self.assertNotIn("wiki_Second-Page.md", contents)
        self.assertNotIn("site_b.md", contents)
        self.assertIn(b"Changed.", contents["wiki_Home.md"])
        self.assertIn(old_home, self.fx.owui.files)
        self.assertEqual(summary["unlinked_left"]["count"], 3)
        self.assertIn(old_home, [f["id"] for f in summary["unlinked_left"]["files"]])
        bundle = {p.name: p.read_bytes() for p in self.fx.bundle.glob("*.md")}
        self.assertEqual(contents, bundle)

        self.assertEqual(json.dumps([self.fx.owui.kbs[other], self.fx.owui.files[other_file]], default=str),
                         other_before)
        self.assertFalse([p for _m, p in self.fx.owui.requests if other in p or other_file in p])

    def owned(self, name, data, user_id=None):
        return self.fx.owui.add_file(None, name, data, {"owner": "owui-doc-sync", "kb": "ecosystem-public",
                                                        "source": "https://example.invalid/" + name}, user_id)

    def writes(self):
        return [(m, urllib.parse.urlsplit(p).path) for m, p in self.fx.owui.requests if m != "GET"]

    def uploads(self):
        return [p for m, p in self.fx.owui.requests
                if m == "POST" and urllib.parse.urlsplit(p).path == "/api/v1/files/"]

    def test_sync_lists_unlinked_uploads_and_never_deletes_a_file(self):
        self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        # (API key, users.enable_status, failing path, own id known)
        cases = [(False, True, None, True), (True, True, None, True), (True, False, None, False),
                 (False, True, "/api/v1/auths/", False)]
        for api_key, status, failing, known in cases:
            with self.subTest(api_key=api_key, status=status, failing=failing):
                self.fx.owui.api_key, self.fx.owui.status_enabled = api_key, status
                self.fx.owui.fail = (lambda m, p, failing=failing: p == failing) if failing else None
                stray = self.owned("wiki_Stray.md", b"Source: stray\n\nNo page needs this.\n")
                self.fx.owui.requests.clear()
                code, summary, output = self.fx.sync()
                self.assertEqual(code, 0, output)
                self.assertEqual(summary["own_user_known"], known)
                self.assertIn(stray, self.fx.owui.files)
                listed = [{"name": "wiki_Stray.md", "id": stray}] if known else []
                self.assertEqual(summary["unlinked_left"], {"count": len(listed), "files": listed})
                if known:
                    self.assertIn("1 upload(s) of this job are not linked", output)
                self.assertEqual(self.writes(), [])
                self.assertNotIn(TOKEN, output)
                self.fx.owui.delete(stray)

    def test_sync_never_touches_a_file_of_another_user_with_spoofed_metadata(self):
        manifest = self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        kb_id = self.fx.owui.kb_by_name("ecosystem-public")["id"]
        stray = self.owned("wiki_Stray.md", b"Source: stray\n\nNo page needs this.\n", "u2")
        unneeded = self.owned("wiki_Gone.md", b"Source: gone\n\nNo page needs this either.\n", "u2")
        self.fx.owui.kbs[kb_id]["files"].append(unneeded)
        home = next(f for f in self.fx.owui.kbs[kb_id]["files"]
                    if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        self.fx.owui.files[home]["user_id"] = "u2"
        self.fx.owui.files[home]["filename"] = self.fx.owui.files[home]["meta"]["name"] = "Renamed.md"
        before = {f: json.dumps(self.fx.owui.files[f], default=str) for f in (stray, unneeded, home)}
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertTrue(summary["own_user_known"])
        self.assertEqual((summary["removed"], summary["unlinked_left"]["count"]), (1, 0))
        self.assertEqual(summary["name_differs"], {"count": 1, "files": [{"page": "wiki_Home.md", "name": "Renamed.md",
                                                                         "id": home}]})
        self.assertEqual(summary["unchanged"], len(manifest["files"]))
        self.assertEqual({f: json.dumps(self.fx.owui.files[f], default=str) for f in before}, before)
        self.assertNotIn(unneeded, self.fx.owui.kbs[kb_id]["files"])
        self.assertEqual(self.writes(), [("POST", f"/api/v1/knowledge/{kb_id}/file/remove")])

    def test_sync_only_unlinks_when_its_user_id_is_unknown(self):
        self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        self.fx.owui.api_key, self.fx.owui.status_enabled = True, False
        stray = self.owned("wiki_Stray.md", b"Source: stray\n\nNo page needs this.\n")
        kb_id = self.fx.owui.kb_by_name("ecosystem-public")["id"]
        (self.fx.wiki / "Second-Page.md").unlink()
        self.fx.commit("remove Second-Page")
        self.fx.build()
        removed = next(f for f in self.fx.owui.kbs[kb_id]["files"]
                       if self.fx.owui.files[f]["meta"]["name"] == "wiki_Second-Page.md")
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertFalse(summary["own_user_known"])
        self.assertEqual((summary["removed"], summary["unlinked_left"]["count"]), (1, 0))
        self.assertIn("user id is unknown", output)
        self.assertIn(stray, self.fx.owui.files)
        self.assertIn(removed, self.fx.owui.files)
        self.assertNotIn(removed, self.fx.owui.kbs[kb_id]["files"])
        self.assertEqual(self.writes(), [("POST", f"/api/v1/knowledge/{kb_id}/file/remove")])

    def test_sync_never_deletes_a_file_another_knowledge_base_links(self):
        self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        kb = self.fx.owui.kb_by_name("ecosystem-public")
        shared = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Second-Page.md")
        self.assertEqual(self.fx.owui.files[shared]["meta"]["data"]["owner"], "owui-doc-sync")
        other = self.fx.owui.add_kb("other-kb")
        self.fx.owui.kbs[other]["files"].append(shared)
        (self.fx.wiki / "Second-Page.md").unlink()
        self.fx.commit("remove Second-Page")
        self.fx.build()
        self.fx.owui.requests.clear()
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 0)
        self.assertEqual(summary["removed"], 1)
        self.assertNotIn("wiki_Second-Page.md", self.fx.owui.kb_contents("ecosystem-public"))
        self.assertIn(shared, self.fx.owui.files)
        self.assertEqual(self.fx.owui.kbs[other]["files"], [shared])
        self.assertEqual(summary["unlinked_left"], {"count": 1, "files": [{"name": "wiki_Second-Page.md",
                                                                           "id": shared}]})
        self.assertEqual(self.writes(), [("POST", f"/api/v1/knowledge/{kb['id']}/file/remove")])

    def test_sync_relinks_only_completed_unlinked_uploads(self):
        manifest = self.fx.build()
        home = (self.fx.bundle / "wiki_Home.md").read_bytes()
        second = (self.fx.bundle / "wiki_Second-Page.md").read_bytes()
        relink = self.owned("wiki_Home.md", home)
        pending = self.owned("wiki_Second-Page.md", second)
        self.fx.owui.files[pending]["data"]["status"] = "pending"
        stale = self.owned("wiki_Gone.md", b"Source: gone\n\nA page that is no longer in the sources.\n")
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["relinked"]), (len(manifest["files"]), 1))
        files = self.fx.owui.kb_by_name("ecosystem-public")["files"]
        self.assertIn(relink, files)
        self.assertNotIn(pending, files)
        self.assertEqual(len(self.uploads()), len(manifest["files"]) - 1)
        self.assertEqual(summary["unlinked_left"]["count"], 2)
        self.assertEqual(sorted(f["id"] for f in summary["unlinked_left"]["files"]), sorted([pending, stale]))
        self.assertIn(stale, self.fx.owui.files)
        expected = {e["name"]: (self.fx.bundle / e["name"]).read_bytes() for e in manifest["files"]}
        self.assertEqual(self.fx.owui.kb_contents("ecosystem-public"), expected)

    def test_sync_unlinks_a_file_with_the_same_text_before_it_adds_the_page(self):
        manifest = self.fx.build()
        kb_id = self.fx.owui.add_kb("ecosystem-public")
        home = (self.fx.bundle / "wiki_Home.md").read_bytes()
        # Other bytes, same extracted text: Open WebUI refuses a second file with that text hash in the Knowledge
        # base's vectors, so the page can only be added after this file is unlinked.
        other = self.fx.owui.add_file(kb_id, "Home.txt", home.replace(b"\n", b"\r\n"), user_id="u2")
        self.fx.owui.files[other]["hash"] = hashlib.sha256(home).hexdigest()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["removed"]), (len(manifest["files"]), 1))
        kb = self.fx.owui.kbs[kb_id]
        self.assertNotIn(other, kb["files"])
        self.assertEqual(sorted(kb["indexed"]), sorted(kb["files"]))
        self.fx.owui.kbs[kb_id]["files"].append(other)
        self.fx.owui.kbs[kb_id]["indexed"].append(other)
        page = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        self.assertEqual(self.fx.owui.route("POST", f"/api/v1/knowledge/{kb_id}/file/update", {},
                                            json.dumps({"file_id": page}).encode(), {})[0], 400)

    def test_sync_reindexes_a_kept_file_whose_text_a_removed_copy_shared(self):
        self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        kb = self.fx.owui.kb_by_name("ecosystem-public")
        home = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        copy = self.fx.owui.add_file(kb["id"], "Home copy.md", self.fx.owui.files[home]["content"], user_id="u2")
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["removed"], summary["reindexed"]), (1, 1))
        self.assertNotIn(copy, kb["files"])
        self.assertIn(home, kb["indexed"])
        self.assertEqual(sorted(kb["indexed"]), sorted(kb["files"]))
        self.assertEqual(self.writes(), [("POST", f"/api/v1/knowledge/{kb['id']}/file/remove"),
                                         ("POST", f"/api/v1/knowledge/{kb['id']}/file/update")])

    def test_sync_compares_its_own_sha256_so_ui_edits_last_until_the_page_changes(self):
        manifest = self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        kb = self.fx.owui.kb_by_name("ecosystem-public")
        home = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        entry = next(e for e in manifest["files"] if e["name"] == "wiki_Home.md")
        self.assertEqual(self.fx.owui.files[home]["meta"]["data"]["sha256"], entry["sha256"])
        edited = b"Edited in the UI.\n"
        self.fx.owui.edit_content(home, edited)
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["updated"], summary["removed"]), (0, 0, 0))
        self.assertEqual(self.writes(), [])
        (self.fx.wiki / "Home.md").write_text("# Home\n\nChanged at the source.\n", encoding="utf-8")
        self.fx.commit("change Home")
        self.fx.build()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual(summary["updated"], 1)
        self.assertIn(b"Changed at the source.", self.fx.owui.kb_contents("ecosystem-public")["wiki_Home.md"])

    def test_sync_matches_by_content_hash_and_never_renames(self):
        manifest = self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        self.assertEqual(self.fx.sync()[1]["name_differs"], {"count": 0, "files": []})
        kb = self.fx.owui.kb_by_name("ecosystem-public")
        home = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        self.fx.owui.files[home]["meta"]["name"] = self.fx.owui.files[home]["filename"] = "Renamed in the UI.md"
        for dry_run in (True, False):
            self.fx.owui.requests.clear()
            code, summary, output = self.fx.sync(*(["--dry-run"] if dry_run else []))
            self.assertEqual(code, 0, output)
            self.assertNotIn("rename", "\n".join(line for line in output.splitlines() if line.startswith("PLAN")))
            self.assertEqual((summary["added"], summary["removed"], summary["unchanged"]),
                             (0, 0, len(manifest["files"])))
            self.assertEqual(summary["name_differs"], {"count": 1, "files": [
                {"page": "wiki_Home.md", "name": "Renamed in the UI.md", "id": home}]})
            self.assertEqual(self.writes(), [])
        self.assertEqual(self.fx.owui.files[home]["meta"]["name"], "Renamed in the UI.md")
        # Content someone else put in the Knowledge base under another name counts as present.
        site_index = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "site_index.md")
        kb["files"].remove(site_index)
        copy = self.fx.owui.add_file(kb["id"], "copy.md", self.fx.owui.files[site_index]["content"])
        self.fx.owui.delete(site_index)
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["removed"]), (0, 0))
        self.assertEqual(self.uploads(), [])
        self.assertEqual(self.fx.owui.files[copy]["meta"]["name"], "copy.md")

    def test_sync_removes_a_file_that_is_not_from_the_sources_but_keeps_its_file(self):
        self.fx.build()
        kb = self.fx.owui.add_kb("ecosystem-public")
        stray = self.fx.owui.add_file(kb, "notes.md", b"not from the wiki or the site")
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 0)
        self.assertEqual(summary["removed"], 1)
        self.assertNotIn("notes.md", self.fx.owui.kb_contents("ecosystem-public"))
        self.assertIn(stray, self.fx.owui.files)

    def test_dry_run_writes_nothing(self):
        manifest = self.fx.build()
        code, summary, output = self.fx.sync("--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(summary["dry_run"])
        self.assertEqual(summary["added"], len(manifest["files"]))
        self.assertIn("PLAN create Knowledge base 'ecosystem-public'", output)
        self.assertEqual({m for m, _ in self.fx.owui.requests}, {"GET"})
        self.assertEqual(len(self.fx.owui.kbs), 0)
        self.assertEqual(self.fx.owui.files, {})

    def test_token_never_appears_in_output(self):
        self.fx.build()
        outputs = [self.fx.sync()[2], self.fx.sync("--dry-run")[2]]
        self.fx.owui.fail = lambda method, path: method == "GET"
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 1)
        self.assertFalse(summary["ok"])
        self.assertIn("HTTP 500", output)
        outputs.append(output)
        for output in outputs:
            self.assertNotIn(TOKEN, output)

    def test_failures_exit_non_zero(self):
        manifest = self.fx.build()
        self.fx.owui.fail = lambda method, path: path.endswith("/file/add")
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 1)
        self.assertFalse(summary["ok"])
        # The first upload could not be linked; it stays, listed, and the next run links it.
        self.assertEqual(len(self.fx.owui.files), 1)
        self.assertEqual(summary["unlinked_left"]["count"], 1)
        self.fx.owui.fail = None
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["relinked"], summary["added"]), (1, len(manifest["files"])))
        self.assertEqual(len(self.fx.owui.files), len(manifest["files"]))
        (self.fx.bundle / "extra.md").write_text("x", encoding="utf-8")
        code, _summary, output = self.fx.sync()
        self.assertEqual(code, 1)
        self.assertIn("does not match its manifest", output)
        (self.fx.bundle / "extra.md").unlink()
        code, _out, err = self.fx.run("sync", "--bundle", self.fx.bundle, "--base-url", self.fx.owui_server.url,
                                      "--token-file", Path(self.fx.tmp.name) / "missing")
        self.assertEqual(code, 1)
        self.assertIn("cannot read the token file", err)


if __name__ == "__main__":
    unittest.main()
