"""The Windows images of the host and the guest lane: the plans, the checks and the receipts of the workflows
windows-image-publish.yml and windows-image-verify.yml (docs/windows-images.md).

An image is <registry>/<owner>/<repository>/windows-<role>, tagged sha-<full sha of the commit>, built from
docker/windows/<role>/Dockerfile on the base pinned by digest in docker/windows/images.json; that file also names the runner
of each place (the laptop's self-hosted runner, or none while none is registered on this repository) and the least free
space of each place. The registry is ghcr.io, the registry of the git host of this repository. Standard library only.

The facts of a run reach the tool through the environment, never through the command line of a step:
  IMAGE_OWNER, IMAGE_REPOSITORY       the owner and the name of the repository
  IMAGE_REVISION                      the full sha of the commit the image is built from
  IMAGE_ROLE                          host, guest or both (publication); one role (verification)
  IMAGE_WHERE                         publication: laptop or hosted
  IMAGE_PLACE                         verification: laptop, hosted or both
  IMAGE_DIGEST                        verification: the digest of the published image
  IMAGE_INSPECT, IMAGE_RUN,           the JSON of `docker image inspect`, the JSON line the container printed,
  IMAGE_FACTS                         the JSON of the engine facts
  IMAGE_SECONDS                       durations in seconds: pull=..., build=..., push=... or pull=..., run=...
  IMAGE_RECEIPT                       where a check writes its receipt (JSON)
  IMAGE_RECEIPTS                      verify-matrix: the folder that holds the receipts of a publication
Commands (standard output: the plans as JSON, a check as its report line):
  plan [--output FILE]   the publication: the registry, the tag and the matrix entries of the selected roles for the place;
                         --output appends `matrix=<JSON>` to FILE (the output file of a step)
  verify-plan            the verification: the matrix entries of the selected places for the role
  image                 one role for the docker commands of a publication step: image, tag, base, labels, build arguments
  check-publish         the pushed image against the plan; writes the receipt of the publication
  check-verify          the pulled image and its run against the plan; writes the receipt of the verification; by hand on
                         the laptop, the plan of the place is not needed
  verify-matrix         the matrix entries for verifying the receipts of a publication, each on its place
Exit code 1, with one line on standard error, when a fact is missing or invalid or a check fails.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

IMAGES = Path(__file__).resolve().parent.parent / "docker" / "windows" / "images.json"
SCHEMA = "ecosystem/windows-images@1"
ROLES = ("host", "guest")
PLACES = ("laptop", "hosted")
REGISTRY = "ghcr.io"
HOSTNAME = "github.com"
RUNBOOK = "docs/windows-images.md"
LABELS = {"role": "io.ecosystem.role", "revision": "io.ecosystem.revision", "base": "io.ecosystem.base",
          "source": "org.opencontainers.image.source"}
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9_.-]+")
BUILD = re.compile(r"\d+\.\d+\.\d+(\.\d+)?")


class Refused(Exception):
    """One line: a fact is missing or invalid, or a check failed."""


def fact(env, name, allowed=None):
    """The value of an environment fact; Refused in one line when it is missing or not one of the allowed values."""
    value = (env.get(name) or "").strip()
    if not value:
        raise Refused(f"{name} is missing")
    if allowed is not None and value not in allowed:
        raise Refused(f"{name} is not one of {', '.join(allowed)}: {value}")
    return value


def facts():
    """The pinned facts of docker/windows/images.json, validated."""
    try:
        data = json.loads(IMAGES.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Refused(f"{IMAGES.name} unreadable ({type(exc).__name__})") from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise Refused(f"{IMAGES.name} is not {SCHEMA}")
    roles = data.get("roles")
    if not isinstance(roles, dict) or set(roles) != set(ROLES):
        raise Refused(f"the roles of {IMAGES.name} are not {' and '.join(ROLES)}")
    for role in ROLES:
        base_ = roles[role].get("base", "")
        name, _, digest = base_.partition("@")
        if not name or not DIGEST.fullmatch(digest):
            raise Refused(f"the base of {role} is not pinned by digest")
        if not isinstance(roles[role].get("hosted_runner"), str) or not roles[role]["hosted_runner"]:
            raise Refused(f"the hosted runner of {role} is missing")
    laptop = data.get("laptop_runner")
    if laptop is not None and (not isinstance(laptop, list) or not laptop
                               or not all(isinstance(label, str) and label for label in laptop)):
        raise Refused("the runner of the laptop is neither null nor a list of labels")
    for key in ("laptop_free_gb_min", "hosted_free_gb_min"):
        if not isinstance(data.get(key), (int, float)) or data[key] <= 0:
            raise Refused(f"{key} is missing")
    return data


def base(role, data):
    """(name, digest) of the pinned base of the role."""
    name, _, digest = data["roles"][role]["base"].partition("@")
    return name, digest


def owner_and_name(env):
    owner, name = fact(env, "IMAGE_OWNER"), fact(env, "IMAGE_REPOSITORY")
    for label, value in (("IMAGE_OWNER", owner), ("IMAGE_REPOSITORY", name)):
        if not NAME.fullmatch(value):
            raise Refused(f"{label} is not a plain name")
    return owner, name


def image_name(role, env):
    """<registry>/<owner>/<repository>/windows-<role>, lower case: the registry lower-cases every path."""
    owner, name = owner_and_name(env)
    return f"{REGISTRY}/{owner.lower()}/{name.lower()}/windows-{role}"


def tag(env):
    revision = fact(env, "IMAGE_REVISION")
    if not REVISION.fullmatch(revision):
        raise Refused("IMAGE_REVISION is not a full sha")
    return f"sha-{revision}"


def labels(role, env, data):
    """The labels of an image: role, revision, base digest and the source repository (a link the registry shows)."""
    owner, name = owner_and_name(env)
    return {LABELS["role"]: role, LABELS["revision"]: fact(env, "IMAGE_REVISION"), LABELS["base"]: base(role, data)[1],
            LABELS["source"]: f"https://{HOSTNAME}/{owner}/{name}"}


def runner(place, role, data):
    """The runner of a place: the laptop's labels, or the hosted runner of the role's build line. The laptop has no
    workflow place while no self-hosted runner is pinned for this repository: Refused, naming the by-hand route."""
    if place != "laptop":
        return data["roles"][role]["hosted_runner"]
    if data["laptop_runner"] is None:
        raise Refused(f"the laptop has no self-hosted runner pinned for this repository (laptop_runner in "
                      f"{IMAGES.name}); pull and verify there by hand, {RUNBOOK} section 2")
    return list(data["laptop_runner"])


def limits(data):
    """The least free space each place needs on the drive of docker, in GB."""
    return {"laptop_free_gb_min": data["laptop_free_gb_min"], "hosted_free_gb_min": data["hosted_free_gb_min"]}


def plan(env, data=None):
    """The publication plan: the selected roles on the chosen place, as matrix entries."""
    data = data or facts()
    wanted = fact(env, "IMAGE_ROLE", ROLES + ("both",))
    place = fact(env, "IMAGE_WHERE", PLACES)
    roles = ROLES if wanted == "both" else (wanted,)
    return {"schema": SCHEMA, "kind": "publication", "registry": REGISTRY, "tag": tag(env), "place": place,
            "limits": limits(data),
            "matrix": {"include": [{"role": role, "place": place, "runner": runner(place, role, data)} for role in roles]}}


def verification(env, data):
    """The facts of a verification that hold on every place: the role, the image and the digest of the plan."""
    role = fact(env, "IMAGE_ROLE", ROLES)
    digest = fact(env, "IMAGE_DIGEST")
    if not DIGEST.fullmatch(digest):
        raise Refused("IMAGE_DIGEST is not a sha256 digest")
    return role, image_name(role, env), digest


def verify_plan(env, data=None):
    """The verification plan: the selected places for the role, as matrix entries."""
    data = data or facts()
    role, image, digest = verification(env, data)
    place = fact(env, "IMAGE_PLACE", PLACES + ("both",))
    places = PLACES if place == "both" else (place,)
    return {"schema": SCHEMA, "kind": "verification", "registry": REGISTRY, "image": image, "role": role, "digest": digest,
            "limits": limits(data),
            "matrix": {"include": [{"place": p, "runner": runner(p, role, data)} for p in places]}}


def image(env, data=None):
    """The facts of one role that the docker commands of a publication step need."""
    data = data or facts()
    role = fact(env, "IMAGE_ROLE", ROLES)
    name, digest = base(role, data)
    return {"schema": SCHEMA, "role": role, "lane": data["roles"][role]["lane"], "registry": REGISTRY,
            "image": image_name(role, env), "tag": tag(env), "base": data["roles"][role]["base"],
            "base_name": name, "base_digest": digest, "base_tag": data["roles"][role]["base_tag"],
            "dockerfile": f"docker/windows/{role}/Dockerfile", "context": "docker/windows",
            "build_args": {"ROLE": role, "BASE_DIGEST": digest}, "labels": labels(role, env, data),
            "limits": limits(data)}


def load(path, name):
    """A JSON document a workflow step wrote; Refused in one line when it is missing or unreadable."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise Refused(f"{name} is unreadable ({type(exc).__name__})") from None


def load_inspect(env):
    """The object `docker image inspect` describes (the first of the list)."""
    document = load(fact(env, "IMAGE_INSPECT"), "IMAGE_INSPECT")
    if not isinstance(document, list) or not document or not isinstance(document[0], dict):
        raise Refused("IMAGE_INSPECT is not the list docker image inspect writes")
    return document[0]


def label_problems(document, expected, revision=None):
    """What differs between the labels and the platform of an image and what the plan holds."""
    found = (document.get("Config") or {}).get("Labels") or {}
    problems = []
    for key, value in expected.items():
        if value and found.get(key) != value:
            problems.append(f"label {key}")
    if revision is not None and found.get(LABELS["revision"]) != revision:
        problems.append(f"label {LABELS['revision']}")
    if revision is None and not REVISION.fullmatch(found.get(LABELS["revision"]) or ""):
        problems.append(f"label {LABELS['revision']} is not a full sha")
    if document.get("Os") != "windows" or document.get("Architecture") != "amd64":
        problems.append(f"platform {document.get('Os')}/{document.get('Architecture')}")
    return problems


def build_number(version):
    """The parts of a Windows build (10.0.20348.5873) as a tuple of integers; None when it is not one."""
    if not isinstance(version, str) or not BUILD.fullmatch(version):
        return None
    return tuple(int(part) for part in version.split("."))


def seconds(env):
    """The durations of the step as a dict of numbers: pull=12.3 build=4.5 -> {"pull": 12.3, "build": 4.5}."""
    out = {}
    for pair in (env.get("IMAGE_SECONDS") or "").split():
        key, _, value = pair.partition("=")
        try:
            out[key] = round(float(value), 1)
        except ValueError:
            raise Refused(f"IMAGE_SECONDS holds no number for {key}") from None
    return out


def engine_facts(env, name):
    """The JSON of the engine facts a step wrote, or an empty dict when the step wrote none."""
    return load(fact(env, name), name) if env.get(name) else {}


def common(env, kind):
    """The facts both receipts share: kind, role, place, image, engine facts and the durations."""
    role = fact(env, "IMAGE_ROLE", ROLES)
    place = fact(env, "IMAGE_WHERE" if kind == "publication" else "IMAGE_PLACE", PLACES)
    engine = engine_facts(env, "IMAGE_FACTS")
    return {"schema": SCHEMA, "kind": kind, "role": role, "place": place, "image": image_name(role, env),
            "isolation_default": engine.get("isolation_default"), "engine_os_build": engine.get("engine_os_build"),
            "free_gb_before": engine.get("free_gb_before"), "seconds": seconds(env),
            "written_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def check_publish(env, data=None):
    """The receipt of a publication, or Refused naming every difference between the pushed image and the plan."""
    data = data or facts()
    wanted = image(env, data)
    document = load_inspect(env)
    reference = f"{wanted['image']}@"
    digests = [d[len(reference):] for d in document.get("RepoDigests") or [] if d.startswith(reference)]
    problems = [] if digests else ["the image has no digest at the registry"]
    problems += label_problems(document, wanted["labels"])
    if problems:
        raise Refused("; ".join(problems))
    receipt = common(env, "publication")
    receipt.update({"tag": wanted["tag"], "digest": digests[0], "base": wanted["base"], "base_tag": wanted["base_tag"],
                    "base_digest": wanted["base_digest"], "revision": wanted["labels"][LABELS["revision"]],
                    "image_id": document.get("Id"), "image_os_version": document.get("OsVersion"),
                    "size_bytes": document.get("Size")})
    return receipt


def check_verify(env, data=None):
    """The receipt of a verification, or Refused naming every difference between the pulled image, its run and the plan.
    The plan of the place is not needed: the check runs by hand on the laptop, where no workflow runs."""
    data = data or facts()
    role, image, digest = verification(env, data)
    document = load_inspect(env)
    reference = f"{image}@{digest}"
    problems = [] if reference in (document.get("RepoDigests") or []) else ["the pulled image is not the digest of the plan"]
    revision = fact(env, "IMAGE_REVISION") if env.get("IMAGE_REVISION") else None
    problems += label_problems(document, {LABELS["role"]: role, LABELS["base"]: base(role, data)[1]}, revision)
    run = load(fact(env, "IMAGE_RUN"), "IMAGE_RUN")
    if not isinstance(run, dict) or run.get("role") != role or run.get("base") != base(role, data)[1] \
            or build_number(run.get("os_build")) is None:
        problems.append("the container's record is not the role's")
    if problems:
        raise Refused("; ".join(problems))
    receipt = common(env, "verification")
    host, guest = build_number(receipt["engine_os_build"]), build_number(document.get("OsVersion"))
    receipt.update({"digest": digest, "labels": "ok", "run": run, "image_os_version": document.get("OsVersion"),
                    "image_id": document.get("Id"), "size_bytes": document.get("Size"),
                    "process_isolation_possible": None if host is None or guest is None else host >= guest})
    return receipt


def verify_matrix(env):
    """The matrix entries that verify every receipt of a publication on the place it was published; Refused when there is none."""
    folder = Path(fact(env, "IMAGE_RECEIPTS"))
    entries = []
    for path in sorted(folder.glob("*.json")):
        receipt = load(path, path.name)
        if receipt.get("schema") != SCHEMA or receipt.get("kind") != "publication" or receipt.get("place") not in PLACES \
                or not DIGEST.fullmatch(receipt.get("digest") or ""):
            raise Refused(f"{path.name} is not the receipt of a publication")
        entries.append({"role": receipt["role"], "digest": receipt["digest"], "place": receipt["place"]})
    if not entries:
        raise Refused("no receipt of a publication was found")
    return {"schema": SCHEMA, "kind": "verification", "matrix": {"include": entries}}


def line(receipt):
    """The report line of a receipt: one line of key=value pairs that a summary or a handoff can hold (metadata only)."""
    pairs = [f"role={receipt['role']}", f"place={receipt['place']}", f"image={receipt['image']}"]
    if receipt["kind"] == "publication":
        pairs += [f"tag={receipt['tag']}", f"digest={receipt['digest']}", f"base={receipt['base_digest']}"]
    else:
        pairs += [f"digest={receipt['digest']}", "labels=ok", "run=ok"]
        if receipt.get("process_isolation_possible") is not None:
            pairs.append("process_isolation=" + ("yes" if receipt["process_isolation_possible"] else "no"))
    pairs += [f"isolation={receipt['isolation_default']}", f"engine_os_build={receipt['engine_os_build']}"]
    if receipt.get("seconds"):
        pairs.append("seconds=" + ", ".join(f"{key} {receipt['seconds'][key]}" for key in ("pull", "build", "push", "run")
                                            if key in receipt["seconds"]))
    return f"WINIMG-{receipt['kind'].upper()} | " + " | ".join(pairs)


def write(receipt, env):
    """The receipt as JSON to IMAGE_RECEIPT, when the step names a file."""
    if env.get("IMAGE_RECEIPT"):
        Path(env["IMAGE_RECEIPT"]).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main(argv, env, out=sys.stdout, err=sys.stderr):
    """One command; 0 when it printed its plan or line, 1 with the reason on err. `--output FILE` appends `matrix=<JSON>`
    of a plan to FILE, the output file of a step."""
    def output(document):
        if "--output" in argv:
            with open(argv[argv.index("--output") + 1], "a", encoding="utf-8", newline="\n") as step_output:
                print("matrix=" + json.dumps(document["matrix"], separators=(",", ":")), file=step_output)

    try:
        command = argv[0] if argv else ""
        if command == "plan":
            document = plan(env)
            print(json.dumps(document, indent=2), file=out)
            output(document)
        elif command == "verify-plan":
            document = verify_plan(env)
            print(json.dumps(document, indent=2), file=out)
            output(document)
        elif command == "image":
            print(json.dumps(image(env), indent=2), file=out)
        elif command == "check-publish":
            receipt = check_publish(env)
            write(receipt, env)
            print(line(receipt), file=out)
        elif command == "check-verify":
            receipt = check_verify(env)
            write(receipt, env)
            print(line(receipt), file=out)
        elif command == "verify-matrix":
            document = verify_matrix(env)
            print(json.dumps(document, indent=2), file=out)
            output(document)
        else:
            raise Refused(f"unknown command {command!r}")
        return 0
    except Refused as refused:
        print(f"windows-image: {refused}", file=err)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], dict(os.environ)))
