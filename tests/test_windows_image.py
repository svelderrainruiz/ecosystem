"""The Windows image tool (tools/windows_image.py): the plans, the checks and the receipts of the publication and the
verification workflows, with the facts of a run through a dictionary in place of the environment. The laptop has no
workflow place while no self-hosted runner is pinned for this repository; its checks run by hand."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import windows_image as wi

SHA = "c" * 40
DIGEST = "sha256:" + "d" * 64
GUEST_BASE = wi.facts()["roles"]["guest"]["base"].partition("@")[2]
LAPTOP_RUNNER = ["self-hosted", "laptop-local"]


def environment(**changes):
    env = {"IMAGE_OWNER": "Svelderrainruiz", "IMAGE_REPOSITORY": "Ecosystem", "IMAGE_REVISION": SHA,
           "IMAGE_ROLE": "guest", "IMAGE_WHERE": "hosted"}
    env.update(changes)
    return env


def inspected(labels, digests, os_version="10.0.20348.5873", **changes):
    document = {"Id": "sha256:" + "e" * 64, "Os": "windows", "Architecture": "amd64", "OsVersion": os_version,
                "Size": 5000000000, "RepoDigests": digests, "Config": {"Labels": labels}}
    document.update(changes)
    return [document]


def pinned_runner():
    """The facts with a self-hosted runner registered on this repository."""
    data = wi.facts()
    data["laptop_runner"] = list(LAPTOP_RUNNER)
    return data


class Plans(unittest.TestCase):
    def test_the_plan_holds_one_entry_per_selected_role_for_the_place(self):
        plan = wi.plan(environment(IMAGE_ROLE="both", IMAGE_WHERE="hosted"))
        self.assertEqual(plan["registry"], "ghcr.io")
        self.assertEqual(plan["tag"], "sha-" + SHA)
        self.assertEqual(plan["matrix"]["include"], [{"role": "host", "place": "hosted", "runner": "windows-2025"},
                                                     {"role": "guest", "place": "hosted", "runner": "windows-2022"}])
        self.assertEqual(plan["limits"], {"laptop_free_gb_min": 25, "hosted_free_gb_min": 20})

    def test_the_laptop_is_a_workflow_place_only_once_a_runner_is_registered(self):
        refused = "the laptop has no self-hosted runner pinned for this repository"
        with self.assertRaises(wi.Refused) as caught:
            wi.plan(environment(IMAGE_WHERE="laptop"))
        self.assertIn(refused, str(caught.exception))
        self.assertIn("docs/windows-images.md section 2", str(caught.exception))
        with self.assertRaises(wi.Refused) as caught:
            wi.verify_plan(environment(IMAGE_PLACE="both", IMAGE_DIGEST=DIGEST))
        self.assertIn(refused, str(caught.exception))
        with patch.object(wi, "facts", return_value=pinned_runner()):
            plan = wi.plan(environment(IMAGE_WHERE="laptop"))
            self.assertEqual(plan["matrix"]["include"], [{"role": "guest", "place": "laptop", "runner": LAPTOP_RUNNER}])
            both = wi.verify_plan(environment(IMAGE_PLACE="both", IMAGE_DIGEST=DIGEST))
            self.assertEqual(both["matrix"]["include"], [{"place": "laptop", "runner": LAPTOP_RUNNER},
                                                         {"place": "hosted", "runner": "windows-2022"}])

    def test_the_pinned_runner_is_neither_null_nor_a_list_of_labels(self):
        for value in ("self-hosted", [], [""]):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "images.json"
                path.write_text(json.dumps({**wi.facts(), "laptop_runner": value}), encoding="utf-8")
                with patch.object(wi, "IMAGES", path), self.assertRaises(wi.Refused) as caught:
                    wi.facts()
                self.assertEqual(str(caught.exception), "the runner of the laptop is neither null nor a list of labels")

    def test_the_plan_refuses_a_role_or_a_place_it_does_not_know(self):
        with self.assertRaises(wi.Refused) as caught:
            wi.plan(environment(IMAGE_ROLE="nope"))
        self.assertEqual(str(caught.exception), "IMAGE_ROLE is not one of host, guest, both: nope")
        with self.assertRaises(wi.Refused) as caught:
            wi.plan(environment(IMAGE_WHERE="office"))
        self.assertEqual(str(caught.exception), "IMAGE_WHERE is not one of laptop, hosted: office")
        with self.assertRaises(wi.Refused) as caught:
            wi.plan({"IMAGE_ROLE": "host"})
        self.assertEqual(str(caught.exception), "IMAGE_WHERE is missing")

    def test_the_image_name_is_lower_case_and_the_tag_the_full_sha(self):
        self.assertEqual(wi.image_name("host", environment()), "ghcr.io/svelderrainruiz/ecosystem/windows-host")
        self.assertEqual(wi.tag(environment()), "sha-" + SHA)
        with self.assertRaises(wi.Refused) as caught:
            wi.tag(environment(IMAGE_REVISION=SHA[:8]))
        self.assertEqual(str(caught.exception), "IMAGE_REVISION is not a full sha")
        with self.assertRaises(wi.Refused) as caught:
            wi.image_name("host", environment(IMAGE_OWNER="svelderrainruiz/ecosystem"))
        self.assertEqual(str(caught.exception), "IMAGE_OWNER is not a plain name")

    def test_the_image_holds_what_the_docker_commands_of_a_step_need(self):
        image = wi.image(environment())
        self.assertEqual((image["image"], image["tag"]), ("ghcr.io/svelderrainruiz/ecosystem/windows-guest", "sha-" + SHA))
        self.assertEqual((image["dockerfile"], image["context"]), ("docker/windows/guest/Dockerfile", "docker/windows"))
        self.assertEqual(image["build_args"], {"ROLE": "guest", "BASE_DIGEST": GUEST_BASE})
        self.assertEqual(image["base"], wi.facts()["roles"]["guest"]["base"])
        self.assertEqual(image["labels"]["io.ecosystem.role"], "guest")
        self.assertEqual(image["labels"]["io.ecosystem.base"], GUEST_BASE)
        self.assertEqual(image["labels"]["org.opencontainers.image.source"], "https://github.com/Svelderrainruiz/Ecosystem")
        self.assertNotEqual(wi.image(environment(IMAGE_ROLE="host"))["base_digest"], GUEST_BASE)

    def test_the_verification_plan_covers_the_places_for_the_role(self):
        host = wi.verify_plan(environment(IMAGE_ROLE="host", IMAGE_PLACE="hosted", IMAGE_DIGEST=DIGEST))
        self.assertEqual(host["matrix"]["include"], [{"place": "hosted", "runner": "windows-2025"}])
        self.assertEqual(host["image"], "ghcr.io/svelderrainruiz/ecosystem/windows-host")
        self.assertEqual((host["registry"], host["digest"]), ("ghcr.io", DIGEST))
        with self.assertRaises(wi.Refused) as caught:
            wi.verify_plan(environment(IMAGE_PLACE="hosted", IMAGE_DIGEST=DIGEST[7:]))
        self.assertEqual(str(caught.exception), "IMAGE_DIGEST is not a sha256 digest")
        with self.assertRaises(wi.Refused) as caught:
            wi.verify_plan(environment(IMAGE_ROLE="both", IMAGE_PLACE="hosted", IMAGE_DIGEST=DIGEST))
        self.assertEqual(str(caught.exception), "IMAGE_ROLE is not one of host, guest: both")


class Checks(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def write(self, name, document, raw=None):
        path = self.root / name
        path.write_text(raw if raw is not None else json.dumps(document), encoding="utf-8")
        return str(path)

    def engine(self, build="10.0.26300.9974"):
        return self.write("engine.json", {"isolation_default": "hyperv", "engine_os_build": build, "free_gb_before": 59.2})

    def published(self, labels=None, digests=None, **changes):
        image = wi.image(environment())
        env = environment(
            IMAGE_INSPECT=self.write("inspect.json", inspected(image["labels"] if labels is None else labels,
                                                                [f"{image['image']}@{DIGEST}"] if digests is None else digests)),
            IMAGE_FACTS=self.engine(), IMAGE_SECONDS="pull=310.04 build=41.6 push=655")
        env.update(changes)
        return env, image

    def test_check_publish_writes_the_receipt_of_the_pushed_image(self):
        env, image = self.published(IMAGE_RECEIPT=str(self.root / "receipt.json"))
        receipt = wi.check_publish(env)
        wi.write(receipt, env)
        self.assertEqual((receipt["kind"], receipt["role"], receipt["place"], receipt["digest"]),
                         ("publication", "guest", "hosted", DIGEST))
        self.assertEqual((receipt["tag"], receipt["base_digest"], receipt["revision"]), (image["tag"], GUEST_BASE, SHA))
        self.assertEqual(receipt["seconds"], {"pull": 310.0, "build": 41.6, "push": 655.0})
        self.assertEqual((receipt["isolation_default"], receipt["engine_os_build"], receipt["free_gb_before"]),
                         ("hyperv", "10.0.26300.9974", 59.2))
        saved = json.loads(Path(env["IMAGE_RECEIPT"]).read_text(encoding="utf-8"))
        self.assertEqual((saved["schema"], saved["digest"]), (wi.SCHEMA, DIGEST))
        line = wi.line(receipt)
        self.assertTrue(line.startswith(f"WINIMG-PUBLICATION | role=guest | place=hosted | image={image['image']} | tag=sha-{SHA} | digest={DIGEST}"))
        self.assertIn("seconds=pull 310.0, build 41.6, push 655.0", line)

    def test_check_publish_names_every_difference_with_the_plan(self):
        env, _ = self.published(labels={**wi.image(environment())["labels"], "io.ecosystem.role": "host"},
                                digests=["ghcr.io/svelderrainruiz/ecosystem/windows-host@" + DIGEST])
        with self.assertRaises(wi.Refused) as caught:
            wi.check_publish(env)
        self.assertEqual(str(caught.exception), "the image has no digest at the registry; label io.ecosystem.role")
        env, image = self.published()
        Path(env["IMAGE_INSPECT"]).write_text(json.dumps(inspected(image["labels"], [f"{image['image']}@{DIGEST}"], Os="linux")),
                                              encoding="utf-8")
        with self.assertRaises(wi.Refused) as caught:
            wi.check_publish(env)
        self.assertEqual(str(caught.exception), "platform linux/amd64")
        with self.assertRaises(wi.Refused) as caught:
            wi.check_publish({**env, "IMAGE_INSPECT": str(self.root / "missing.json")})
        self.assertEqual(str(caught.exception), "IMAGE_INSPECT is unreadable (FileNotFoundError)")
        with self.assertRaises(wi.Refused) as caught:
            wi.check_publish(self.published(IMAGE_SECONDS="pull=abc")[0])
        self.assertEqual(str(caught.exception), "IMAGE_SECONDS holds no number for pull")

    def test_check_verify_reads_the_run_and_the_engine_by_hand_on_the_laptop(self):
        # No self-hosted runner is registered on this repository: the laptop verifies by hand, so the check needs no runner.
        labels = {"io.ecosystem.role": "guest", "io.ecosystem.base": GUEST_BASE, "io.ecosystem.revision": SHA}
        run = {"role": "guest", "base": GUEST_BASE, "os_build": "10.0.20348.5873", "user": "ContainerAdministrator",
               "powershell": "5.1"}
        def verification(**changes):
            env = environment(
                IMAGE_PLACE="laptop", IMAGE_DIGEST=DIGEST,
                IMAGE_INSPECT=self.write("inspect.json", inspected(labels, [f"ghcr.io/svelderrainruiz/ecosystem/windows-guest@{DIGEST}"])),
                IMAGE_RUN=self.write("run.txt", run, raw=json.dumps(run) + "\n"),
                IMAGE_FACTS=self.engine(), IMAGE_SECONDS="pull=95.3 run=12.1")
            env.pop("IMAGE_REVISION")  # the verification workflow sets no revision: the label itself must be a full sha
            env.update(changes)
            return env
        env = verification()
        receipt = wi.check_verify(env)
        self.assertEqual((receipt["kind"], receipt["place"], receipt["digest"], receipt["labels"], receipt["run"]),
                         ("verification", "laptop", DIGEST, "ok", run))
        self.assertIs(receipt["process_isolation_possible"], True)
        self.assertEqual(
            wi.line(receipt),
            "WINIMG-VERIFICATION | role=guest | place=laptop | image=ghcr.io/svelderrainruiz/ecosystem/windows-guest | "
            f"digest={DIGEST} | labels=ok | run=ok | process_isolation=yes | isolation=hyperv | "
            "engine_os_build=10.0.26300.9974 | seconds=pull 95.3, run 12.1")
        old = self.write("old.json", {"isolation_default": "process", "engine_os_build": "10.0.19041.1"})
        self.assertIs(wi.check_verify(verification(IMAGE_FACTS=old))["process_isolation_possible"], False)
        with self.assertRaises(wi.Refused) as caught:
            wi.check_verify(verification(IMAGE_RUN=self.write("other.txt", {**run, "role": "host"})))
        self.assertEqual(str(caught.exception), "the container's record is not the role's")
        with self.assertRaises(wi.Refused) as caught:
            wi.check_verify(verification(IMAGE_INSPECT=self.write("other.json", inspected(labels, [f"ghcr.io/svelderrainruiz/ecosystem/windows-guest@sha256:" + "f" * 64]))))
        self.assertEqual(str(caught.exception), "the pulled image is not the digest of the plan")
        short = self.write("short.json", inspected({**labels, "io.ecosystem.revision": SHA[:7]}, [f"ghcr.io/svelderrainruiz/ecosystem/windows-guest@{DIGEST}"]))
        with self.assertRaises(wi.Refused) as caught:
            wi.check_verify(verification(IMAGE_INSPECT=short))
        self.assertEqual(str(caught.exception), "label io.ecosystem.revision is not a full sha")
        with self.assertRaises(wi.Refused) as caught:
            wi.check_verify(verification(IMAGE_REVISION="f" * 40))
        self.assertEqual(str(caught.exception), "label io.ecosystem.revision")

    def test_verify_matrix_verifies_every_publication_on_its_place(self):
        folder = self.root / "receipts"
        folder.mkdir()
        env, _ = self.published(IMAGE_RECEIPT=str(folder / "windows-image-publish-guest.json"))
        wi.write(wi.check_publish(env), env)
        with self.assertRaises(wi.Refused) as caught:
            wi.verify_matrix({"IMAGE_RECEIPTS": str(self.root / "empty")})
        self.assertEqual(str(caught.exception), "no receipt of a publication was found")
        self.assertEqual(wi.verify_matrix({"IMAGE_RECEIPTS": str(folder)})["matrix"]["include"],
                         [{"role": "guest", "digest": DIGEST, "place": "hosted"}])
        laptop, _ = self.published(IMAGE_WHERE="laptop", IMAGE_RECEIPT=str(folder / "windows-image-publish-guest-laptop.json"))
        wi.write(wi.check_publish(laptop), laptop)
        self.assertEqual(wi.verify_matrix({"IMAGE_RECEIPTS": str(folder)})["matrix"]["include"],
                         [{"role": "guest", "digest": DIGEST, "place": "laptop"},
                          {"role": "guest", "digest": DIGEST, "place": "hosted"}])
        (folder / "notes.json").write_text('{"schema": "other"}', encoding="utf-8")
        with self.assertRaises(wi.Refused) as caught:
            wi.verify_matrix({"IMAGE_RECEIPTS": str(folder)})
        self.assertEqual(str(caught.exception), "notes.json is not the receipt of a publication")


class Commands(unittest.TestCase):
    def test_the_commands_fail_in_one_line_and_write_the_matrix_to_the_step_file(self):
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(wi.main(["plan"], {}, out, err), 1)
        self.assertEqual(err.getvalue().strip(), "windows-image: IMAGE_ROLE is missing")
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(wi.main(["nope"], environment(), out, err), 1)
        self.assertEqual(err.getvalue().splitlines()[-1], "windows-image: unknown command 'nope'")
        self.assertEqual(wi.main(["plan"], environment(IMAGE_WHERE="laptop"), out, err), 1)
        self.assertIn("pull and verify there by hand", err.getvalue().splitlines()[-1])
        with tempfile.TemporaryDirectory() as folder:
            step = Path(folder) / "output"
            self.assertEqual(wi.main(["plan", "--output", str(step)], environment(IMAGE_ROLE="both"), out, err), 0)
            document = json.loads(out.getvalue())
            self.assertEqual([entry["role"] for entry in document["matrix"]["include"]], ["host", "guest"])
            written = step.read_text(encoding="utf-8")
            self.assertEqual(written, 'matrix=' + json.dumps(document["matrix"], separators=(",", ":")) + "\n")
            self.assertEqual(wi.main(["verify-matrix", "--output", str(step)], {"IMAGE_RECEIPTS": folder}, out, err), 1)
        out = io.StringIO()
        self.assertEqual(wi.main(["image"], environment(IMAGE_ROLE="host"), out, err), 0)
        self.assertEqual(json.loads(out.getvalue())["role"], "host")


if __name__ == "__main__":
    unittest.main()
