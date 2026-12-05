"""ecosystem#64: tools/owui_doc_sync.py, the owui-doc-sync job of SYS-REQ-041 and SYS-REQ-042. The wiki is a git
repository made in a temporary folder, the site is served by http.server on 127.0.0.1, and Open WebUI is a fake that
implements the Knowledge and Files endpoints of Open WebUI 0.13.4 that the job uses. No test uses the network."""
import contextlib
import email.parser
import email.policy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "tok-SECRET-0123456789"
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
    def log_message(self, *args):
        pass


class FakeOpenWebUI:
    """State and request log of a fake Open WebUI 0.13.4: GET /api/v1/knowledge/, POST /api/v1/knowledge/create,
    GET /api/v1/knowledge/{id}/files, POST /api/v1/knowledge/{id}/file/add, /file/remove?delete_file= and
    /sync/cleanup, POST and GET /api/v1/files/, GET /api/v1/files/{id}/process/status, POST /api/v1/files/{id}/rename
    and DELETE /api/v1/files/{id}."""

    PAGE = 2

    def __init__(self):
        self.kbs = {}
        self.files = {}
        self.requests = []
        self.fail = None
        self.role = "admin"
        self.api_key = False
        self.user_id = "u1"
        self.status_enabled = True
        self.lock = threading.Lock()

    def add_kb(self, name):
        kb_id = str(uuid.uuid4())
        self.kbs[kb_id] = {"id": kb_id, "name": name, "description": "", "files": []}
        return kb_id

    def add_file(self, kb_id, name, data, metadata=None, user_id=None):
        file_id = str(uuid.uuid4())
        self.files[file_id] = {"id": file_id, "user_id": user_id or self.user_id, "filename": name,
                               "content": data, "data": {"status": "completed"},
                               "meta": {"name": name, "size": len(data), "file_hash": hashlib.sha256(data).hexdigest(),
                                        "data": metadata or {}}}
        if kb_id:
            self.kbs[kb_id]["files"].append(file_id)
        return file_id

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
                    if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                        return self.reply(401, {"detail": "Not authenticated"})
                    if fake.fail and fake.fail(method, url.path):
                        return self.reply(500, {"detail": f"boom {self.headers.get('Authorization')}"})
                    code, result = fake.route(method, url.path, query, body, self.headers)
                self.reply(code, result)

            def do_GET(self):
                self.handle_any("GET")

            def do_POST(self):
                self.handle_any("POST")

            def do_DELETE(self):
                self.handle_any("DELETE")

        return Handler

    def page(self, items, query):
        page = int(query.get("page", 1))
        return {"items": items[(page - 1) * self.PAGE: page * self.PAGE], "total": len(items)}

    def public(self, file_id):
        item = self.files[file_id]
        return {k: item[k] for k in ("id", "user_id", "filename", "data", "meta")}

    def route(self, method, path, query, body, headers):
        parts = path.strip("/").split("/")[2:]
        if method == "GET" and path == "/api/v1/auths/":
            if self.api_key:
                return 403, {"detail": "A human session is required."}
            return 200, {"token": TOKEN, "token_type": "Bearer", "id": self.user_id, "name": "t",
                         "role": self.role}
        if method == "GET" and path == "/api/v1/users/user/status":
            if not self.status_enabled:
                return 403, {"detail": "action prohibited"}
            return 200, {"id": self.user_id, "email": "t@example.invalid", "name": "t", "role": self.role}
        if method == "GET" and path == "/api/v1/users/default/permissions":
            return (200, {"workspace": {}}) if self.role == "admin" else (401, {"detail": "access prohibited"})
        if method == "GET" and path == "/api/v1/knowledge/":
            return 200, self.page([{k: kb[k] for k in ("id", "name", "description")} for kb in self.kbs.values()],
                                  query)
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
            if method == "POST" and parts[2:] == ["rename"]:
                name = json.loads(body)["filename"]
                self.files[file_id]["filename"] = name
                self.files[file_id]["meta"]["name"] = name
                return 200, self.public(file_id)
            if method == "DELETE" and len(parts) == 2:
                self.delete(file_id)
                return 200, {"message": "File deleted successfully"}
        if parts[:1] == ["knowledge"] and len(parts) >= 3 and parts[1] in self.kbs:
            kb = self.kbs[parts[1]]
            if method == "GET" and parts[2:] == ["files"]:
                return 200, self.page([self.public(f) for f in kb["files"]], query)
            form = json.loads(body or b"{}")
            if method == "POST" and parts[2:] == ["file", "add"]:
                if form["file_id"] not in self.files:
                    return 400, {"detail": "not found"}
                file_hash = self.files[form["file_id"]]["meta"]["file_hash"]
                if any(self.files[f]["meta"]["file_hash"] == file_hash for f in kb["files"] if f != form["file_id"]):
                    return 400, {"detail": "Duplicate content detected."}
                if form["file_id"] not in kb["files"]:
                    kb["files"].append(form["file_id"])
                return 200, {"id": kb["id"], "files": [self.public(form["file_id"])]}
            if method == "POST" and parts[2:] == ["file", "remove"]:
                if form["file_id"] not in kb["files"]:
                    return 400, {"detail": "not found"}
                kb["files"].remove(form["file_id"])
                if query.get("delete_file", "true") == "true":
                    self.delete(form["file_id"])
                return 200, {"id": kb["id"], "files": []}
            if method == "POST" and parts[2:] == ["sync", "cleanup"]:
                for file_id in form["file_ids"]:
                    if file_id in self.files and file_id in kb["files"]:
                        kb["files"].remove(file_id)
                        if not any(file_id in other["files"] for other in self.kbs.values()):
                            self.delete(file_id)
                return 200, {"status": True}
        return 404, {"detail": f"no route {method} {path}"}

    def delete(self, file_id):
        """Like files.py:1052-1069, deleting a file also unlinks it from every Knowledge base."""
        for kb in self.kbs.values():
            if file_id in kb["files"]:
                kb["files"].remove(file_id)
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
        self.assertNotIn(old_home, self.fx.owui.files)
        bundle = {p.name: p.read_bytes() for p in self.fx.bundle.glob("*.md")}
        self.assertEqual(contents, bundle)

        self.assertEqual(json.dumps([self.fx.owui.kbs[other], self.fx.owui.files[other_file]], default=str),
                         other_before)
        self.assertFalse([p for _m, p in self.fx.owui.requests if other in p or other_file in p])

    def owned(self, name, data, user_id=None):
        return self.fx.owui.add_file(None, name, data, {"owner": "owui-doc-sync", "kb": "ecosystem-public",
                                                        "source": "https://example.invalid/" + name}, user_id)

    def uploads(self):
        return [p for m, p in self.fx.owui.requests
                if m == "POST" and urllib.parse.urlsplit(p).path == "/api/v1/files/"]

    def writes(self):
        return [(m, urllib.parse.urlsplit(p).path) for m, p in self.fx.owui.requests if m != "GET"]

    def test_sync_keeps_stray_uploads_unless_the_token_is_admin(self):
        self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        # (role, API key, users.enable_status, failing path, reported role, own id known, deleted)
        cases = [("user", False, True, None, "user", True, False), ("user", True, True, None, "user", True, False),
                 ("user", True, False, None, "not admin", False, False),
                 ("admin", False, True, None, "admin", True, True), ("admin", True, True, None, "admin", True, True),
                 ("admin", True, False, None, "admin", False, False),
                 ("admin", False, True, "/api/v1/auths/", "unknown", False, False)]
        for role, api_key, status, failing, reported, known, deleted in cases:
            with self.subTest(role=role, api_key=api_key, status=status, failing=failing):
                self.fx.owui.role, self.fx.owui.api_key, self.fx.owui.status_enabled = role, api_key, status
                self.fx.owui.fail = (lambda m, p, failing=failing: p == failing) if failing else None
                stray = self.owned("wiki_Stray.md", b"Source: stray\n\nNo page needs this.\n")
                code, summary, output = self.fx.sync()
                self.assertEqual(code, 0, output)
                self.assertEqual((summary["token_role"], summary["own_user_known"]), (reported, known))
                self.assertEqual(stray not in self.fx.owui.files, deleted)
                self.assertEqual((summary["orphans_deleted"], summary["orphans_kept"]),
                                 (int(deleted), int(not deleted and known)))
                if not deleted:
                    self.fx.owui.delete(stray)
                if not deleted and known:
                    self.assertIn("keeping 1 unlinked upload(s)", output)
                    self.assertIn("wiki_Stray.md", output)
                self.assertNotIn(TOKEN, output)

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
        self.assertEqual((summary["token_role"], summary["own_user_known"]), ("admin", True))
        self.assertEqual((summary["removed"], summary["renamed"], summary["orphans_deleted"]), (1, 0, 0))
        self.assertEqual(summary["unchanged"], len(manifest["files"]))
        self.assertEqual({f: json.dumps(self.fx.owui.files[f], default=str) for f in before}, before)
        self.assertNotIn(unneeded, self.fx.owui.kbs[kb_id]["files"])
        self.assertEqual(self.writes(), [("POST", f"/api/v1/knowledge/{kb_id}/file/remove")])

    def test_sync_deletes_nothing_when_its_user_id_is_unknown(self):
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
        self.assertEqual((summary["token_role"], summary["own_user_known"]), ("admin", False))
        self.assertEqual((summary["removed"], summary["orphans_deleted"]), (1, 0))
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
        self.assertFalse([p for _m, p in self.fx.owui.requests if "delete_file=true" in p])

    def test_sync_relinks_or_deletes_unlinked_uploads(self):
        manifest = self.fx.build()
        home = (self.fx.bundle / "wiki_Home.md").read_bytes()
        relink = self.owned("wiki_Home.md", home)
        stale = self.owned("wiki_Gone.md", b"Source: gone\n\nA page that is no longer in the sources.\n")
        kept = self.owned("wiki_Kept.md", b"Source: kept\n\nLinked by someone else.\n")
        other = self.fx.owui.add_kb("other-kb")
        self.fx.owui.kbs[other]["files"].append(kept)
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["relinked"], summary["orphans_deleted"]),
                         (len(manifest["files"]), 1, 1))
        self.assertIn(relink, self.fx.owui.kb_by_name("ecosystem-public")["files"])
        self.assertEqual(len(self.uploads()), len(manifest["files"]) - 1)
        self.assertNotIn(stale, self.fx.owui.files)
        self.assertIn(kept, self.fx.owui.files)
        self.assertEqual(self.fx.owui.kbs[other]["files"], [kept])
        expected = {e["name"]: (self.fx.bundle / e["name"]).read_bytes() for e in manifest["files"]}
        self.assertEqual(self.fx.owui.kb_contents("ecosystem-public"), expected)

    def test_sync_matches_by_content_hash_when_a_file_is_renamed(self):
        manifest = self.fx.build()
        self.assertEqual(self.fx.sync()[0], 0)
        kb = self.fx.owui.kb_by_name("ecosystem-public")
        home = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "wiki_Home.md")
        self.fx.owui.files[home]["meta"]["name"] = self.fx.owui.files[home]["filename"] = "Renamed in the UI.md"
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["removed"], summary["renamed"], summary["unchanged"]),
                         (0, 0, 1, len(manifest["files"])))
        self.assertEqual(self.uploads(), [])
        self.assertEqual(self.fx.owui.files[home]["meta"]["name"], "wiki_Home.md")
        # Content someone else put in the Knowledge base under another name counts as present.
        site_index = next(f for f in kb["files"] if self.fx.owui.files[f]["meta"]["name"] == "site_index.md")
        kb["files"].remove(site_index)
        copy = self.fx.owui.add_file(kb["id"], "copy.md", self.fx.owui.files[site_index]["content"])
        self.fx.owui.delete(site_index)
        self.fx.owui.requests.clear()
        code, summary, output = self.fx.sync()
        self.assertEqual(code, 0, output)
        self.assertEqual((summary["added"], summary["removed"], summary["renamed"]), (0, 0, 0))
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
        self.fx.build()
        self.fx.owui.fail = lambda method, path: path.endswith("/file/add")
        code, summary, _ = self.fx.sync()
        self.assertEqual(code, 1)
        self.assertFalse(summary["ok"])
        self.assertEqual(self.fx.owui.files, {})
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
