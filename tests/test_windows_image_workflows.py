"""The Windows image workflows: windows-image-publish.yml publishes the host and the guest image on the hosted runner of
the role's build line (and on the laptop once a self-hosted runner is registered on this repository) and hands each receipt
to windows-image-verify.yml, which pulls the image by its digest on that place and verifies it. These tests hold the rules of
both files and of docker/windows; the workflows are read as text (this repository depends on the standard library only)."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
DOCKER = ROOT / "docker" / "windows"
FILES = ("windows-image-publish.yml", "windows-image-verify.yml")
FORBIDDEN = ("--privileged", "--mount", "--volume", "--publish", "gh api")
LOGIN = r"(?m)^\s*\$env:IMAGE_TOKEN \| docker login \$plan\.registry --username \$env:IMAGE_ACTOR --password-stdin > \$null 2>&1$"
CHECKOUT = re.compile(r"(?m)^\s*- uses: actions/checkout@v4$")
SETUP = re.compile(r"(?m)^\s*- uses: actions/setup-python@v5$")
STEP = re.compile(r"(?m)^      - (uses|name):")


def text(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def blocks(lines, opening):
    """The blocks that open with a line matching `opening` (an env, a step): each up to the next line indented no deeper."""
    found, current, indent = [], None, 0
    for line in lines:
        match = re.match(r"^(\s*)\S", line)
        if current is not None:
            if line.strip() and match and len(match.group(1)) <= indent:
                found.append(current)
                current = None
            else:
                current.append(line)
                continue
        if opening.match(line):
            current, indent = [line], len(line) - len(line.lstrip())
    if current is not None:
        found.append(current)
    return ["\n".join(block) for block in found]


def run_blocks(name):
    return blocks(text(name).splitlines(), re.compile(r"^\s*run: \|$"))


def step_blocks(name):
    lines, found, current = text(name).splitlines(), [], []
    for line in lines:
        if STEP.match(line):
            if current:
                found.append("\n".join(current))
            current = [line]
        elif current is not None:
            current.append(line)
    if current:
        found.append("\n".join(current))
    return found


def job_env_blocks(name):
    return blocks(text(name).splitlines(), re.compile(r"^    env:$"))


class PublicationWorkflow(unittest.TestCase):
    def test_publication_runs_only_on_the_operators_dispatch_with_package_write(self):
        publish, verify = text(FILES[0]), text(FILES[1])
        for body in (publish, verify):
            self.assertRegex(body, r"(?m)^on:\n  workflow_dispatch:\n")
            self.assertIsNone(re.search(r"(?m)^\s+(pull_request|pull_request_target|push|schedule):", body))
        self.assertIn("options: [host, guest, both]", publish)
        self.assertIn("options: [hosted, laptop]", publish)
        self.assertIn("options: [hosted, laptop, both]", verify)
        self.assertRegex(publish, r"(?m)^permissions:\n  contents: read\n  packages: write$")
        self.assertRegex(verify, r"(?m)^permissions:\n  contents: read\n  packages: read$")
        self.assertRegex(publish, r"(?m)^concurrency:\n  group: windows-image-publication\n  cancel-in-progress: false$")
        self.assertIn("runs-on: ubuntu-24.04", publish)
        self.assertIn("runs-on: ${{ matrix.runner }}", publish)
        self.assertEqual(publish.count("matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}"), 1)
        self.assertEqual(publish.count("matrix: ${{ fromJSON(needs.collect.outputs.matrix) }}"), 1)
        self.assertIn("uses: ./.github/workflows/windows-image-verify.yml", publish)
        self.assertRegex(verify, r"(?m)^  workflow_call:\n")
        self.assertIn('verify-plan --output "$GITHUB_OUTPUT"', verify)
        self.assertIn('plan --output "$GITHUB_OUTPUT"', publish)
        self.assertIn('verify-matrix --output "$GITHUB_OUTPUT"', publish)

    def test_the_facts_reach_the_steps_through_the_environment_never_the_shell(self):
        for name in FILES:
            for body in run_blocks(name):
                self.assertNotIn("${{", body, name)
        publish = text(FILES[0])
        for fact in ("IMAGE_OWNER: ${{ github.repository_owner }}", "IMAGE_REPOSITORY: ${{ github.event.repository.name }}",
                     "IMAGE_REVISION: ${{ github.sha }}"):
            self.assertEqual(publish.count(fact), 2, fact)  # the plan job and the publish job
        self.assertEqual(publish.count("IMAGE_TOKEN: ${{ github.token }}"), 1)  # the publish job alone
        self.assertIn("IMAGE_ACTOR: ${{ github.actor }}", publish)
        for fact in ("IMAGE_ROLE: ${{ matrix.role }}", "IMAGE_WHERE: ${{ matrix.place }}"):
            self.assertEqual(publish.count(fact), 1, fact)
        verify = text(FILES[1])
        for fact in ("IMAGE_ROLE: ${{ inputs.role }}", "IMAGE_DIGEST: ${{ inputs.digest }}"):
            self.assertEqual(verify.count(fact), 2, fact)  # the plan job and the verify job
        self.assertEqual(verify.count("IMAGE_PLACE: ${{ matrix.place }}"), 1)
        self.assertEqual(verify.count("IMAGE_PLACE: ${{ inputs.place }}"), 1)

    def test_the_docker_configuration_is_temporary_and_the_container_runs_without_a_host(self):
        for name in FILES:
            body = text(name)
            for env in job_env_blocks(name):  # GitHub refuses the runner context in the env of a job
                self.assertNotIn("${{ runner.", env)
            self.assertEqual(body.count('"DOCKER_CONFIG=$env:DOCKER_CONFIG" | Add-Content -LiteralPath $env:GITHUB_ENV'), 1)
            removals = [step for step in step_blocks(name) if "Remove the docker configuration of the job" in step]
            self.assertEqual(len(removals), 1)
            self.assertIn("if: always()", removals[0])
            self.assertIn('Remove-Item -LiteralPath "$env:RUNNER_TEMP\\docker-config" -Recurse -Force', removals[0])
            self.assertRegex(body, LOGIN)
            for line in body.splitlines():
                if "| docker login" in line or line.strip().startswith("docker login"):
                    self.assertIn("> $null 2>&1", line)
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, line)
            uploads = [step for step in step_blocks(name) if "upload-artifact" in step]
            self.assertEqual(len(uploads), 1)
            self.assertIn("if-no-files-found: ignore", uploads[0])
            receipts = [line.strip() for line in body.splitlines() if "IMAGE_RECEIPT:" in line]
            paths = [line.strip()[len("path: "):] for line in body.splitlines() if line.strip().startswith("path: ${{ runner.temp }}")]
            self.assertEqual(receipts, ["IMAGE_RECEIPT: " + path for path in paths])
        verify = text(FILES[1])
        run = [body for body in run_blocks(FILES[1]) if "docker run" in body]
        self.assertEqual(len(run), 1)
        self.assertIn('docker run --rm --network none --label ecosystem.proof=1 "$($plan.image)@$($plan.digest)"', run[0])
        self.assertNotIn("--isolation", run[0])
        downloads = [step for step in step_blocks(FILES[0]) if "download-artifact" in step]
        self.assertEqual(len(downloads), 1)
        self.assertNotIn("if-no-files-found", downloads[0])

    def test_each_step_checks_its_free_space_before_docker_pulls(self):
        for name in FILES:
            body = text(name)
            first = [block for block in step_blocks(name) if "name: Read the engine and check the free space" in block]
            self.assertEqual(len(first), 1)
            self.assertIn("docker info --format '{{.Isolation}}'", first[0])
            self.assertIn("docker version --format '{{.Server.OsVersion}}'", first[0])
            self.assertIn("AvailableFreeSpace", first[0])
            self.assertIn("free_gb_min", first[0])
            names = [step.splitlines()[0].strip() for step in step_blocks(name)]
            engine_step = names.index("- name: Read the engine and check the free space")
            pull = "- name: Pull the base" if "publish" in name else "- name: Pull the image by its digest"
            self.assertEqual(names[engine_step + 1:engine_step + 3], ["- name: Log in to the registry", pull])
            self.assertIn("Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY", "".join(run_blocks(name)))

    def test_checkout_holds_no_credential_and_python_is_the_pinned_interpreter(self):
        for name in FILES:
            body = text(name)
            for step in step_blocks(name):
                if "actions/checkout@v4" in step:
                    self.assertIn("persist-credentials: false", step)
                if "actions/setup-python@v5" in step:
                    self.assertIn("python-version-file: .python-version", step)
            # every job that runs the tool reads the pinned interpreter first
            jobs = re.split(r"(?m)^  (\w+):\n", body)
            for index in range(1, len(jobs), 2):
                if "tools/windows_image.py" in jobs[index + 1]:
                    self.assertIn("python-version-file: .python-version", jobs[index + 1], jobs[index])


class Material(unittest.TestCase):
    def setUp(self):
        self.images = json.loads((DOCKER / "images.json").read_text(encoding="utf-8"))
        self.roles = self.images["roles"]

    def test_the_material_covers_the_two_roles_pinned_by_digest(self):
        self.assertEqual(self.images["schema"], "ecosystem/windows-images@1")
        self.assertEqual(set(self.roles), {"host", "guest"})
        self.assertIsNone(self.images["laptop_runner"])  # no self-hosted runner is registered on this repository
        self.assertEqual((self.images["laptop_free_gb_min"], self.images["hosted_free_gb_min"]), (25, 20))
        self.assertEqual((self.roles["host"]["hosted_runner"], self.roles["guest"]["hosted_runner"]), ("windows-2025", "windows-2022"))
        self.assertEqual((self.roles["host"]["base_tag"], self.roles["guest"]["base_tag"]), ("ltsc2025", "ltsc2022"))
        self.assertEqual({path.parent.name for path in DOCKER.glob("*/Dockerfile")}, {"host", "guest"})
        for role, facts in self.roles.items():
            base = facts["base"]
            self.assertRegex(base, r"^mcr\.microsoft\.com/windows/servercore@sha256:[0-9a-f]{64}$")
            dockerfile = (DOCKER / role / "Dockerfile").read_text(encoding="utf-8")
            self.assertRegex(dockerfile, rf"(?m)^FROM {re.escape(base)}$")
            self.assertIn(f"ARG BASE_DIGEST={base.partition('@')[2]}", dockerfile)
            self.assertIn(f"ARG ROLE={role}", dockerfile)
            self.assertIn("ENV ECOSYSTEM_ROLE=${ROLE} ECOSYSTEM_BASE=${BASE_DIGEST}", dockerfile)
            self.assertIn('ENTRYPOINT ["powershell", "-NoProfile", "-NonInteractive", "-File", "C:\\\\ecosystem\\\\verify.ps1"]', dockerfile)
            self.assertIn("COPY verify.ps1 C:\\ecosystem\\verify.ps1", dockerfile)
            self.assertNotIn("installer", dockerfile)  # payload-free: the installer's files are copied in at run time

    def test_the_self_check_names_the_role_and_the_base_and_fails_without_them(self):
        script = (DOCKER / "verify.ps1").read_text(encoding="utf-8")
        self.assertIn("$env:ECOSYSTEM_ROLE", script)
        self.assertIn("$env:ECOSYSTEM_BASE", script)
        self.assertIn("if (-not $role -or -not $base) { exit 1 }", script)
        self.assertIn("$record | ConvertTo-Json -Compress", script)

    def test_gitattributes_and_readme_name_the_material(self):
        self.assertIn("docker/windows/** text eol=lf", (ROOT / ".gitattributes").read_text(encoding="utf-8"))
        self.assertIn("docs/windows-images.md", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "docs" / "windows-images.md").exists())
        self.assertIn("docker/windows/images.json", (ROOT / "docs" / "windows-images.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
