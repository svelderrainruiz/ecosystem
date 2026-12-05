"""The local configuration, %LOCALAPPDATA%\\Ecosystem\\concentrator.json. It holds the private hosts, so it is never committed."""
import copy
import json
import os
import re
import tempfile
from pathlib import Path

CONFIG_ENV = "ECOSYSTEM_CONCENTRATOR_CONFIG"
CONFIG_NAME = "concentrator.json"
SERVER_STATE_NAME = "server.json"
STAGING_PREFIX, STAGING_SUFFIX = ".concentrator-", ".tmp"
DEFAULT_PORT = 8765

DEFAULTS = {
    "workstation_ssh_alias": "",
    "workstation_owui_url": "",
    "workstation_owui_unit": "open-webui.service",
    "workstation_ollama_port": 11434,
    "thirdparty_owui_url": "",
    "owui_origins": [],
    "members": [],
    "handoff": {"repo": "", "issue": 0, "comment_id": 0, "first_column": "Stream"},
    "billing": {"user": "", "included_credits": 0},
    "requirement_sources": [],
    "serve_port": DEFAULT_PORT,
    "display": "full",
    "public_aliases": {},
    "persona_ollama_url": "",
    "persona_model": "qwen3:8b",
    "persona_canonical": False,
}
DISPLAYS = ("full", "public")
ALIAS_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+$")
SANDBOX_KIT_NAME = "sandbox-kit"
SANDBOX_EXCHANGE_NAME = "sandbox-exchange"
SECRETS_NAME = "secrets"
CANONICAL_NAME = "canonical"


class ConfigError(Exception):
    """The configuration file exists but cannot be used."""


def data_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return Path(base) / "Ecosystem"


def config_path(env=None):
    """Absolute, because `serve` changes its working folder and the .wsb shortcut must not depend on one."""
    env = os.environ if env is None else env
    override = env.get(CONFIG_ENV)
    return Path(os.path.abspath(override if override else data_dir(env) / CONFIG_NAME))


def status_dir(path):
    """Generated files live beside the configuration file, so a test configuration keeps them out of the real folder."""
    return Path(path).parent / "status"


def server_state(path):
    """Where `serve` records its port and stop token, so `stop` ends exactly the server this configuration started."""
    return status_dir(path) / SERVER_STATE_NAME


def sandbox_kit_dir(path):
    """The downloaded, pinned sandbox kit; mapped read-only into Windows Sandbox. An uninstall removes it."""
    return Path(path).parent / SANDBOX_KIT_NAME


def sandbox_exchange_dir(path):
    """The only folder Windows Sandbox may write: its IP, its sshd host key, its log and its heartbeat. An uninstall removes it."""
    return Path(path).parent / SANDBOX_EXCHANGE_NAME


def secrets_dir(path):
    """The per-user sandbox key; never mapped into the sandbox, and kept by an uninstall."""
    return Path(path).parent / SECRETS_NAME


def canonical_dir(path):
    """The derived files of the canonical capture (`python -m concentrator canonical`); mapped read-only into Windows Sandbox
    only while persona_canonical is true. An uninstall removes it."""
    return Path(path).parent / CANONICAL_NAME


def write_atomic(path, data):
    """Replaces `path` through a staging file of this call's own, so concurrent writers never share a temporary name. The
    staging name does not borrow `path`'s name, so a long name or a `name:stream` cannot make it invalid or a stream."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=STAGING_PREFIX, suffix=STAGING_SUFFIX)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load(path):
    """Returns (config, note). A missing file gives the defaults and a note; a damaged one is a ConfigError."""
    path = Path(path)
    cfg = copy.deepcopy(DEFAULTS)
    if not path.is_file():
        return cfg, f"no configuration at {path}; using defaults"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"cannot read {path}: {e}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold a JSON object")
    for key, value in data.items():
        if isinstance(DEFAULTS.get(key), dict) and isinstance(value, dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    port = cfg["serve_port"]
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ConfigError("serve_port must be a whole number from 1024 to 65535")
    if not isinstance(cfg["owui_origins"], list) or not all(isinstance(o, str) for o in cfg["owui_origins"]):
        raise ConfigError("owui_origins must be a list of origins such as \"https://chat.example\"")
    if cfg["display"] not in DISPLAYS:
        raise ConfigError("display must be \"full\" or \"public\"")
    if not isinstance(cfg["persona_canonical"], bool):
        raise ConfigError("persona_canonical must be true or false")
    check_aliases(cfg["public_aliases"])
    return cfg, ""


def check_aliases(aliases):
    """public_aliases: {"owner/repo": {"name": "PROJECT_0", "abstract": "one line"}}; the abstract is optional."""
    if not isinstance(aliases, dict):
        raise ConfigError('public_aliases must be an object such as {"owner/repo": {"name": "PROJECT_0", "abstract": "..."}}')
    for repo, entry in aliases.items():
        if not ALIAS_REPO.match(repo):
            raise ConfigError(f"public_aliases: {repo!r} is not an owner/repo name")
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"].strip():
            raise ConfigError(f"public_aliases: {repo!r} needs a non-empty \"name\"")
        if not isinstance(entry.get("abstract", ""), str):
            raise ConfigError(f"public_aliases: the abstract of {repo!r} must be text")
