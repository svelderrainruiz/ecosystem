"""The machine inventory SBOM and filing.json of the filing kit (ecosystem#106).

`inventory.cdx.json` is CycloneDX 1.5 and holds subjects 2 to 4 of the machine SBOM: the plugins copies at their pinned commits (2),
the installed-programs registry metadata (3: name, version and publisher only) and the filing kit itself (4). LBA merges it into
`machine.cdx.json` at every capture Start (labview-benchmark-actor#247); the kit never writes that file. The document has no
timestamp and a serial number derived from its content, so the same machine gives the same bytes on every rerun.

Redaction: no serial or licence-key shape, no user name and no path under a user profile reaches the inventory or the receipt.
`validate_inventory` is the structural check (the role of ProjectBuddy's Test-SbomArtifact.ps1, which this repository does not vendor).
"""
import json
import ntpath
import os
import re
import uuid

from .detect import env_get

FILING_SCHEMA = "ecosystem-filing@1"
INVENTORY_SCHEMA = "ecosystem-inventory@1"
UNINSTALL = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall"
PROFILE_LIST = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList"
KIT_NAME = "ecosystem-filing-kit"
# CycloneDX 1.5 component.type (bom-1.5.schema.json).
COMPONENT_TYPES = frozenset({"application", "framework", "library", "container", "platform", "operating-system", "device",
                             "device-driver", "firmware", "file", "machine-learning-model", "data"})
SERIAL = re.compile(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NAMESPACE = uuid.UUID("6f1d3c52-9d0e-4c1b-8a51-0f0a6a2f1060")
REDACTED = "[redacted]"
_PROFILE_PATH = re.compile(r"(?i)(?:\b[a-z]:)?\\(?:users|documents and settings)\\[^\"\r\n;,|<>]*")
_PROFILE_VAR = re.compile(r"(?i)%(?:userprofile|homepath|appdata|localappdata|username)%[^\"\r\n;,|<>]*")
# The licence-key shape of installer/log.py, and a long token of capitals and digits (a serial number or product key).
_LICENCE_SHAPE = re.compile(r"\b[A-Z0-9]{4,6}(?:-[A-Z0-9]{4,6}){2,}\b")
_SERIAL_SHAPE = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{10,}\b")
_NOT_PEOPLE = {"public", "default", "default user", "all users", "systemprofile", "localservice", "networkservice", "administrator",
               "defaultapppool"}


class Redactor:
    """Removes user-profile paths, licence-key and serial shapes, and the given user names (whole words, any case)."""

    def __init__(self, user_names=()):
        names = sorted({n for n in user_names if isinstance(n, str) and len(n.strip()) >= 3 and n.strip().casefold() not in _NOT_PEOPLE},
                       key=len, reverse=True)
        self._names = re.compile(r"(?i)(?<!\w)(?:%s)(?!\w)" % "|".join(re.escape(n.strip()) for n in names)) if names else None

    def __call__(self, text):
        text = _PROFILE_PATH.sub(REDACTED, text)
        text = _PROFILE_VAR.sub(REDACTED, text)
        text = _LICENCE_SHAPE.sub(REDACTED, text)
        text = _SERIAL_SHAPE.sub(REDACTED, text)
        return self._names.sub(REDACTED, text) if self._names else text

    def deep(self, obj):
        """A copy of obj with every string value redacted (keys are the kit's own and stay as they are)."""
        if isinstance(obj, dict):
            return {k: self.deep(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.deep(v) for v in obj]
        return self(obj) if isinstance(obj, str) else obj

    def leaks(self, obj):
        """Every string in obj (keys included) that redaction would change: what would leak if written as is."""
        found = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                found += self.leaks(k) + self.leaks(v)
        elif isinstance(obj, list):
            for v in obj:
                found += self.leaks(v)
        elif isinstance(obj, str) and self(obj) != obj:
            found.append(obj)
        return found


def user_names(reg, environ):
    """The account names of this PC: the folder names of its user profiles and the name this process runs under."""
    names = set()
    for sid in reg.subkeys(PROFILE_LIST, 64):
        v = reg.values(f"{PROFILE_LIST}\\{sid}", 64) or {}
        path = v.get("ProfileImagePath")
        if isinstance(path, str) and path.strip():
            names.add(ntpath.basename(path.strip().rstrip("\\")))
    for var in ("USERNAME", "USER"):
        value = env_get(environ, var)
        if value:
            names.add(value)
    return sorted(names)


def installed_programs(reg, redact):
    """Name, version and publisher of each program in the machine's uninstall registry (both views): no install path, product
    code, owner or serial is read. System components, updates and patches are left out; equal entries are listed once."""
    seen = set()
    for view in (64, 32):
        for key in reg.subkeys(UNINSTALL, view):
            v = reg.values(f"{UNINSTALL}\\{key}", view) or {}
            name = v.get("DisplayName")
            if not isinstance(name, str) or not name.strip():
                continue
            if v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ReleaseType") in ("Update", "Hotfix", "Security Update"):
                continue
            fields = [redact(" ".join(x.split())) if isinstance(x, str) else "" for x in (name, v.get("DisplayVersion"), v.get("Publisher"))]
            seen.add(tuple(fields))
    return sorted(seen, key=lambda e: (tuple(s.casefold() for s in e), e))


def _github_purl(url, commit):
    m = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?", url)
    return f"pkg:github/{m.group(1)}/{m.group(2)}@{commit}" if m else None


def _subject(n):
    return [{"name": "ecosystem:subject", "value": str(n)}]


def build_inventory(copies, programs, kit_version, kit_sha256=None):
    """copies: the ready plugins copies ({name, url, commit}); programs: (name, version, publisher) tuples."""
    components = []
    for c in copies:
        comp = {"type": "application", "bom-ref": f"plugins-copy:{c['name']}", "name": c["name"], "version": c["commit"]}
        purl = _github_purl(c["url"], c["commit"])
        if purl:
            comp["purl"] = purl
        comp["externalReferences"] = [{"type": "vcs", "url": c["url"]}]
        comp["properties"] = _subject(2)
        components.append(comp)
    for i, (name, version, publisher) in enumerate(programs, 1):
        comp = {"type": "application", "bom-ref": f"installed-program:{i}", "name": name}
        if version:
            comp["version"] = version
        if publisher:
            comp["publisher"] = publisher
        comp["properties"] = _subject(3)
        components.append(comp)
    kit = {"type": "application", "bom-ref": "filing-kit", "name": KIT_NAME, "version": kit_version}
    if kit_sha256:
        kit["hashes"] = [{"alg": "SHA-256", "content": kit_sha256}]
    kit["properties"] = _subject(4)
    components.append(kit)
    body = {
        "metadata": {
            "component": {"type": "platform", "bom-ref": "machine", "name": "ecosystem-machine-inventory"},
            "tools": {"components": [{"type": "application", "name": KIT_NAME, "version": kit_version}]},
            "properties": [{"name": "ecosystem:schema", "value": INVENTORY_SCHEMA}, {"name": "ecosystem:subjects", "value": "2,3,4"}],
        },
        "components": components,
    }
    serial = uuid.uuid5(NAMESPACE, json.dumps(body, sort_keys=True, ensure_ascii=False))
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{serial}", "version": 1, **body}


def _component_errors(where, comp, refs):
    errors = []
    if not isinstance(comp, dict):
        return [f"{where} is not an object"]
    if comp.get("type") not in COMPONENT_TYPES:
        errors.append(f"{where} has no valid CycloneDX 1.5 type: {comp.get('type')!r}")
    name = comp.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{where} has no name")
    ref = comp.get("bom-ref")
    if ref is not None:
        if not isinstance(ref, str) or not ref:
            errors.append(f"{where} has a bom-ref that is not a non-empty string")
        elif ref in refs:
            errors.append(f"{where} repeats the bom-ref {ref!r}")
        else:
            refs.add(ref)
    return errors


def validate_inventory(doc):
    """Structural check of a CycloneDX 1.5 document; returns the list of problems (empty when valid)."""
    if not isinstance(doc, dict):
        return ["the document is not a JSON object"]
    errors = []
    if doc.get("bomFormat") != "CycloneDX":
        errors.append(f"bomFormat is {doc.get('bomFormat')!r}, expected 'CycloneDX'")
    if doc.get("specVersion") != "1.5":
        errors.append(f"specVersion is {doc.get('specVersion')!r}, expected '1.5'")
    if "serialNumber" in doc and not (isinstance(doc["serialNumber"], str) and SERIAL.fullmatch(doc["serialNumber"])):
        errors.append("serialNumber is not a urn:uuid")
    if "version" in doc and not (type(doc["version"]) is int and doc["version"] >= 1):
        errors.append("version is not an integer of 1 or more")
    refs = set()
    metadata = doc.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("metadata is not an object")
    elif "component" in metadata:
        errors += _component_errors("metadata.component", metadata["component"], refs)
    components = doc.get("components")
    if not isinstance(components, list):
        errors.append("components is not a list")
    else:
        for i, comp in enumerate(components):
            errors += _component_errors(f"components[{i}]", comp, refs)
    return errors


def filing_doc(paths, label):
    return {"schema": FILING_SCHEMA, "pluginsCopies": list(paths), "labview": label}


def _absolute(path):
    if re.match(r"[A-Za-z]:\\", path) and ntpath.isabs(path):
        return True
    return os.name != "nt" and path.startswith("/")


def validate_filing(doc, label=None):
    """filing.json: exactly schema, pluginsCopies (distinct absolute paths, possibly none) and labview."""
    if not isinstance(doc, dict):
        return ["the document is not a JSON object"]
    errors = []
    if set(doc) != {"schema", "pluginsCopies", "labview"}:
        errors.append(f"keys are {sorted(doc)}, expected ['labview', 'pluginsCopies', 'schema']")
    if doc.get("schema") != FILING_SCHEMA:
        errors.append(f"schema is {doc.get('schema')!r}, expected {FILING_SCHEMA!r}")
    copies = doc.get("pluginsCopies")
    if not isinstance(copies, list):
        errors.append("pluginsCopies is not a list")
    else:
        for i, p in enumerate(copies):
            if not isinstance(p, str) or not _absolute(p):
                errors.append(f"pluginsCopies[{i}] is not an absolute path")
        if len({p.casefold() for p in copies if isinstance(p, str)}) != len(copies):
            errors.append("pluginsCopies repeats a path")
    lv = doc.get("labview")
    if not isinstance(lv, str) or not lv.strip() or (label is not None and lv != label):
        errors.append(f"labview is {lv!r}, expected {label!r}" if label else "labview is not a non-empty string")
    return errors


def dumps(doc):
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
