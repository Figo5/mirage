"""Mirage configuration: an optional TOML file plus a few environment variables.

Every key is optional; a missing file means safe defaults. Anything unknown or
malformed fails loudly at startup with the offending key in the message, so a
typo never silently changes what the proxy does to production traffic.
"""

import os
import tomllib
from dataclasses import dataclass
from typing import Mapping

from mirage.payloads import DECOY_TYPES, DEFAULT_DECOYS

_TOP_KEYS = {"mode", "decoys", "include_paths", "exclude_paths", "max_inject_bytes", "alerts"}
_ALERT_KEYS = {"webhook_url", "redact_query"}


@dataclass(frozen=True)
class Config:
    mode: str = "deceive"
    decoys: tuple[str, ...] = DEFAULT_DECOYS
    include_paths: tuple[str, ...] = ("/",)
    exclude_paths: tuple[str, ...] = ()
    max_inject_bytes: int = 5_000_000
    state_dir: str = "/data"
    webhook_url: str = ""
    redact_query: bool = True


def _str_list(raw: dict, key: str, name: str) -> tuple[str, ...] | None:
    if key not in raw:
        return None
    value = raw[key]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{name}: expected a list of strings")
    return tuple(value)


def load_config(path: str | None, env: Mapping[str, str] = os.environ) -> Config:
    path = path or env.get("MIRAGE_CONFIG", "/config/mirage.toml")
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError:
        raw = {}
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"{os.path.basename(path)}: invalid TOML: {e}") from None

    for key in raw.keys() - _TOP_KEYS:
        raise ValueError(f"{key}: unknown setting")
    alerts = raw.get("alerts", {})
    for key in alerts.keys() - _ALERT_KEYS:
        raise ValueError(f"alerts.{key}: unknown setting")

    kw: dict = {"state_dir": env.get("MIRAGE_STATE_DIR", "/data")}

    if "mode" in raw:
        if raw["mode"] not in ("deceive", "observe"):
            raise ValueError('mode: must be "deceive" or "observe"')
        kw["mode"] = raw["mode"]

    decoys = _str_list(raw, "decoys", "decoys")
    if decoys is not None:
        unknown = [d for d in decoys if d not in DECOY_TYPES]
        if unknown:
            raise ValueError(f"decoys: unknown type(s) {unknown}; known: {list(DECOY_TYPES)}")
        kw["decoys"] = decoys

    for key in ("include_paths", "exclude_paths"):
        paths = _str_list(raw, key, key)
        if paths is not None:
            if not all(p.startswith("/") for p in paths):
                raise ValueError(f"{key}: every path must start with '/'")
            kw[key] = paths

    if "max_inject_bytes" in raw:
        n = raw["max_inject_bytes"]
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError("max_inject_bytes: expected a non-negative integer")
        kw["max_inject_bytes"] = n

    if "webhook_url" in alerts:
        if not isinstance(alerts["webhook_url"], str):
            raise ValueError("alerts.webhook_url: expected a string")
        kw["webhook_url"] = alerts["webhook_url"]
    if "redact_query" in alerts:
        if not isinstance(alerts["redact_query"], bool):
            raise ValueError("alerts.redact_query: expected true or false")
        kw["redact_query"] = alerts["redact_query"]

    return Config(**kw)


def main(env: Mapping[str, str] = os.environ) -> int:
    """``python -m mirage.config``: validate the config before the proxy starts."""
    import sys

    try:
        cfg = load_config(None, env)
    except ValueError as e:
        print(f"mirage: bad config: {e}", file=sys.stderr)
        return 1
    shown = vars(cfg) | {"webhook_url": "set" if cfg.webhook_url else "unset"}  # URL may hold a token
    print("mirage config ok: " + " ".join(f"{k}={v}" for k, v in shown.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
