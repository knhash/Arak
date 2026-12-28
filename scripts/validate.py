#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Validate Arak topic packs and flow configs."""

from __future__ import annotations

import argparse
import datetime as dt
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

try:
    import yaml
except ImportError:
    sys.stderr.write("Missing dependency: pyyaml (uv run scripts/validate.py)\n")
    sys.exit(2)

ROOT = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT / "packs"
FLOWS_DIR = ROOT / "flows"

HANDLE_RE = re.compile(r"^@[a-z0-9_](?:[a-z0-9_.]*[a-z0-9_])?$")
HASHTAG_RE = re.compile(r"^[A-Za-z0-9_]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(
    r"^https://(?:www\.)?youtube\.com/(?:@|c/|channel/|user/)[^/\s?#]+(?:/(?:videos|featured))?/?$"
)
SOURCE_REPO_RE = re.compile(
    r"^(?:(?!\.\.?/)[A-Za-z0-9_.-]+/(?!\.\.?$)[A-Za-z0-9_.-]+|web-verified)$"
)
EXCLUDE_AD_RE = re.compile(
    r"\b(?:ads?|sponsored|promotions?|promos?|advert(?:isement)?s?|paid partnerships?)\b"
)
VALID_FORMATS = {"reels", "posts", "carousels", "mixed"}

MAX_QUERIES = 30
MAX_HASHTAGS = 30
MAX_HANDLES = 50
MAX_YOUTUBE_CHANNELS = 50
MAX_VERIFIED_AGE_DAYS = 90
MAX_LIKES = 25
MAX_ITEMS = 60
MAX_DURATION = 1800
MAX_DWELL_SECONDS = 120
MAX_FLOW_QUERIES = 10
MAX_FLOW_HANDLES = 10
MAX_PER_HANDLE = 10

OPTIONAL_FLOW_INT_BOUNDS = {
    "max_queries": (1, MAX_FLOW_QUERIES),
    "max_handles": (1, MAX_FLOW_HANDLES),
    "max_per_handle": (1, MAX_PER_HANDLE),
}

REQUIRED_FLOW_KEYS_BY_NAME = {
    "seed-search": {"max_queries"},
    "handle-sample": {"max_handles", "max_per_handle"},
}

ALLOWED_YOUTUBE_KEYS = {"channels"}
ALLOWED_YOUTUBE_CHANNEL_KEYS = {"name", "url", "source_repo", "note"}
ALLOWED_INSTAGRAM_KEYS = {"search_queries", "hashtags", "handles"}
ALLOWED_INSTAGRAM_HANDLE_KEYS = {"handle", "last_verified", "note"}

REQUIRED_PACK_KEYS = {
    "schema_version",
    "name",
    "language",
    "format_preference",
    "description",
    "include",
    "exclude",
    "youtube",
    "instagram",
}

REQUIRED_FLOW_KEYS = {
    "schema_version",
    "name",
    "description",
    "max_items_inspected",
    "max_likes",
    "max_duration_seconds",
    "max_consecutive_errors",
    "dwell_seconds_match",
    "dwell_seconds_skip",
    "allow_not_interested",
    "stop_on_checkpoint",
    "verify_video_playback",
}


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError("top-level YAML value must be a mapping")
    return data


def check_duplicates(items: list[str], label: str, errors: list[str], ctx: str) -> None:
    seen: set[str] = set()
    for item in items:
        key = item.strip().lower()
        if key in seen:
            errors.append(f"{ctx}: duplicate {label} entry '{item}'")
        seen.add(key)


def is_strict_int(val: object) -> bool:
    return type(val) is int


def is_finite_number(val: object) -> bool:
    return (
        not isinstance(val, bool)
        and isinstance(val, (int, float))
        and math.isfinite(val)
    )


def normalize_youtube_url(url: str) -> str:
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/")
    for suffix in ("/videos", "/featured"):
        if path.lower().endswith(suffix):
            path = path[: -len(suffix)]
            break
    return f"https://www.youtube.com{path}".lower()


def check_unknown_keys(
    data: dict, allowed: set[str], errors: list[str], ctx: str
) -> None:
    extra = sorted(set(data.keys()) - allowed)
    if extra:
        errors.append(f"{ctx}: unexpected keys: {', '.join(extra)}")


def validate_youtube(yt: object, errors: list[str], ctx: str) -> None:
    if not isinstance(yt, dict):
        errors.append(f"{ctx}: 'youtube' must be a mapping")
        return
    check_unknown_keys(yt, ALLOWED_YOUTUBE_KEYS, errors, f"{ctx}: youtube")
    channels = yt.get("channels")
    if not isinstance(channels, list):
        errors.append(f"{ctx}: 'youtube.channels' must be a list")
        return
    if len(channels) > MAX_YOUTUBE_CHANNELS:
        errors.append(
            f"{ctx}: youtube.channels exceeds max {MAX_YOUTUBE_CHANNELS}"
        )
    seen_urls: set[str] = set()
    for idx, entry in enumerate(channels):
        if not isinstance(entry, dict):
            errors.append(f"{ctx}: youtube.channels[{idx}] must be a mapping")
            continue
        check_unknown_keys(
            entry,
            ALLOWED_YOUTUBE_CHANNEL_KEYS,
            errors,
            f"{ctx}: youtube.channels[{idx}]",
        )
        name = entry.get("name", "")
        url = entry.get("url", "")
        source_repo = entry.get("source_repo", "")
        note = entry.get("note", "")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{ctx}: youtube.channels[{idx}].name must be non-empty")
        if not isinstance(url, str) or not URL_RE.match(url):
            errors.append(
                f"{ctx}: youtube.channels[{idx}].url '{url}' must be an https://youtube.com/ channel URL"
            )
        else:
            norm_url = normalize_youtube_url(url)
            if norm_url in seen_urls:
                errors.append(f"{ctx}: duplicate youtube channel URL '{url}'")
            else:
                seen_urls.add(norm_url)
        if not isinstance(source_repo, str) or not SOURCE_REPO_RE.match(source_repo.strip()):
            errors.append(
                f"{ctx}: youtube.channels[{idx}].source_repo '{source_repo}' must be 'owner/repo' or 'web-verified'"
            )
        if not isinstance(note, str) or not note.strip():
            errors.append(f"{ctx}: youtube.channels[{idx}].note must be non-empty")


def validate_instagram(
    ig: object,
    errors: list[str],
    warnings: list[str],
    ctx: str,
    strict_age: bool = False,
) -> None:
    if not isinstance(ig, dict):
        errors.append(f"{ctx}: 'instagram' must be a mapping")
        return
    check_unknown_keys(ig, ALLOWED_INSTAGRAM_KEYS, errors, f"{ctx}: instagram")
    for key in ("search_queries", "hashtags"):
        val = ig.get(key)
        if not isinstance(val, list) or not all(
            isinstance(x, str) and x.strip() for x in val
        ):
            errors.append(
                f"{ctx}: 'instagram.{key}' must be a list of non-empty strings"
            )

    queries = ig.get("search_queries")
    if isinstance(queries, list):
        if len(queries) > MAX_QUERIES:
            errors.append(f"{ctx}: instagram.search_queries exceeds max {MAX_QUERIES}")
        if all(isinstance(x, str) for x in queries):
            check_duplicates(queries, "instagram.search_queries", errors, ctx)

    hashtags = ig.get("hashtags")
    if isinstance(hashtags, list):
        if len(hashtags) > MAX_HASHTAGS:
            errors.append(f"{ctx}: instagram.hashtags exceeds max {MAX_HASHTAGS}")
        for tag in hashtags:
            if isinstance(tag, str) and not HASHTAG_RE.match(tag):
                errors.append(
                    f"{ctx}: instagram.hashtag '{tag}' must contain only letters, digits, or underscores (no '#', spaces, or punctuation)"
                )
        if all(isinstance(x, str) for x in hashtags):
            check_duplicates(hashtags, "instagram.hashtags", errors, ctx)

    handles = ig.get("handles")
    if not isinstance(handles, list):
        errors.append(f"{ctx}: 'instagram.handles' must be a list")
        return
    if len(handles) > MAX_HANDLES:
        errors.append(f"{ctx}: instagram.handles exceeds max {MAX_HANDLES}")

    if not any(
        isinstance(ig.get(k), list) and len(ig[k]) > 0
        for k in ("search_queries", "hashtags", "handles")
    ):
        errors.append(
            f"{ctx}: instagram must define at least one search_query, hashtag, or handle"
        )

    today = dt.date.today()
    min_verified = today - dt.timedelta(days=MAX_VERIFIED_AGE_DAYS)
    seen_handles: set[str] = set()
    for idx, entry in enumerate(handles):
        if not isinstance(entry, dict):
            errors.append(f"{ctx}: instagram.handles[{idx}] must be a mapping")
            continue
        check_unknown_keys(
            entry,
            ALLOWED_INSTAGRAM_HANDLE_KEYS,
            errors,
            f"{ctx}: instagram.handles[{idx}]",
        )
        handle = entry.get("handle", "")
        last_verified = entry.get("last_verified", "")
        note = entry.get("note", "")
        if (
            not isinstance(handle, str)
            or not HANDLE_RE.match(handle)
            or ".." in handle
            or len(handle) > 31
        ):
            errors.append(
                f"{ctx}: instagram.handles[{idx}].handle '{handle}' must be a valid @lowercase_handle"
            )
        elif handle in seen_handles:
            errors.append(f"{ctx}: duplicate instagram handle '{handle}'")
        else:
            seen_handles.add(handle)
        if not isinstance(last_verified, str) or not DATE_RE.match(last_verified):
            errors.append(
                f"{ctx}: instagram.handles[{idx}].last_verified '{last_verified}' must be YYYY-MM-DD"
            )
        else:
            try:
                verified_date = dt.date.fromisoformat(last_verified)
            except ValueError:
                errors.append(
                    f"{ctx}: instagram.handles[{idx}].last_verified '{last_verified}' is not a valid date"
                )
            else:
                if verified_date > today:
                    errors.append(
                        f"{ctx}: instagram.handles[{idx}].last_verified '{last_verified}' is in the future"
                    )
                elif verified_date < min_verified:
                    msg = f"{ctx}: instagram.handles[{idx}].last_verified '{last_verified}' is older than {MAX_VERIFIED_AGE_DAYS} days"
                    if strict_age:
                        errors.append(msg)
                    else:
                        warnings.append(msg)
        if not isinstance(note, str) or not note.strip():
            errors.append(
                f"{ctx}: instagram.handles[{idx}].note must be a non-empty string"
            )


def validate_pack(
    path: Path, strict_age: bool = False
) -> tuple[list[str], list[str], str | None]:
    errors: list[str] = []
    warnings: list[str] = []
    ctx = str(path.relative_to(ROOT))
    try:
        data = load_yaml(path)
    except Exception as exc:
        return [f"{ctx}: failed to parse YAML: {exc}"], warnings, None

    missing = sorted(REQUIRED_PACK_KEYS - set(data.keys()))
    if missing:
        errors.append(f"{ctx}: missing keys: {', '.join(missing)}")
        return errors, warnings, None

    check_unknown_keys(data, REQUIRED_PACK_KEYS, errors, ctx)

    if not is_strict_int(data["schema_version"]) or data["schema_version"] != 1:
        errors.append(f"{ctx}: schema_version must be integer 1")

    if (
        not isinstance(data["format_preference"], str)
        or data["format_preference"] not in VALID_FORMATS
    ):
        errors.append(
            f"{ctx}: format_preference must be one of {sorted(VALID_FORMATS)}"
        )

    for key in ("name", "language", "description"):
        if not isinstance(data[key], str) or not data[key].strip():
            errors.append(f"{ctx}: '{key}' must be a non-empty string")

    for key in ("include", "exclude"):
        val = data[key]
        if (
            not isinstance(val, list)
            or len(val) == 0
            or not all(isinstance(x, str) and x.strip() for x in val)
        ):
            errors.append(f"{ctx}: '{key}' must be a non-empty list of non-empty strings")
        else:
            check_duplicates(val, key, errors, ctx)

    if isinstance(data["exclude"], list):
        for entry in data["exclude"]:
            if isinstance(entry, str) and EXCLUDE_AD_RE.search(entry.lower()):
                errors.append(
                    f"{ctx}: exclude must not list ads/sponsored/promotions ('{entry}'); reset does not clear them"
                )

    validate_youtube(data["youtube"], errors, ctx)
    validate_instagram(data["instagram"], errors, warnings, ctx, strict_age=strict_age)
    pack_name = data["name"].strip() if isinstance(data["name"], str) else None
    return errors, warnings, pack_name


def validate_range(val: object, label: str, errors: list[str], ctx: str) -> None:
    if (
        not isinstance(val, list)
        or len(val) != 2
        or not all(is_finite_number(n) and 0 <= n <= MAX_DWELL_SECONDS for n in val)
        or val[0] > val[1]
    ):
        errors.append(
            f"{ctx}: '{label}' must be [min, max] with finite 0 <= min <= max <= {MAX_DWELL_SECONDS}"
        )


def validate_flow(path: Path) -> list[str]:
    errors: list[str] = []
    ctx = str(path.relative_to(ROOT))
    try:
        data = load_yaml(path)
    except Exception as exc:
        return [f"{ctx}: failed to parse YAML: {exc}"]

    missing = sorted(REQUIRED_FLOW_KEYS - set(data.keys()))
    if missing:
        errors.append(f"{ctx}: missing keys: {', '.join(missing)}")
        return errors

    allowed_flow_keys = REQUIRED_FLOW_KEYS | set(OPTIONAL_FLOW_INT_BOUNDS.keys())
    check_unknown_keys(data, allowed_flow_keys, errors, ctx)

    if not is_strict_int(data["schema_version"]) or data["schema_version"] != 1:
        errors.append(f"{ctx}: schema_version must be integer 1")

    if not isinstance(data["name"], str) or not data["name"].strip():
        errors.append(f"{ctx}: 'name' must be a non-empty string")
    elif data["name"].strip() != path.stem:
        errors.append(
            f"{ctx}: 'name' ('{data['name']}') must match filename stem ('{path.stem}')"
        )

    for req_key in sorted(REQUIRED_FLOW_KEYS_BY_NAME.get(path.stem, set())):
        if req_key not in data:
            errors.append(f"{ctx}: flow '{path.stem}' requires '{req_key}'")

    if path.stem == "measure" and data["max_likes"] != 0:
        errors.append(f"{ctx}: measure flow must set max_likes to 0")

    if not isinstance(data["description"], str) or not data["description"].strip():
        errors.append(f"{ctx}: 'description' must be a non-empty string")

    if not is_strict_int(data["max_items_inspected"]) or not (
        1 <= data["max_items_inspected"] <= MAX_ITEMS
    ):
        errors.append(f"{ctx}: max_items_inspected must be int in [1, {MAX_ITEMS}]")

    if not is_strict_int(data["max_likes"]) or not (
        0 <= data["max_likes"] <= MAX_LIKES
    ):
        errors.append(f"{ctx}: max_likes must be int in [0, {MAX_LIKES}]")

    if not is_strict_int(data["max_duration_seconds"]) or not (
        60 <= data["max_duration_seconds"] <= MAX_DURATION
    ):
        errors.append(
            f"{ctx}: max_duration_seconds must be int in [60, {MAX_DURATION}]"
        )

    if not is_strict_int(data["max_consecutive_errors"]) or not (
        1 <= data["max_consecutive_errors"] <= 5
    ):
        errors.append(f"{ctx}: max_consecutive_errors must be int in [1, 5]")

    for key, (low, high) in OPTIONAL_FLOW_INT_BOUNDS.items():
        if key in data and (
            not is_strict_int(data[key]) or not (low <= data[key] <= high)
        ):
            errors.append(f"{ctx}: {key} must be int in [{low}, {high}]")

    validate_range(data["dwell_seconds_match"], "dwell_seconds_match", errors, ctx)
    validate_range(data["dwell_seconds_skip"], "dwell_seconds_skip", errors, ctx)

    if data["stop_on_checkpoint"] is not True:
        errors.append(f"{ctx}: stop_on_checkpoint must be true")

    for bkey in ("allow_not_interested", "verify_video_playback"):
        if not isinstance(data[bkey], bool):
            errors.append(f"{ctx}: '{bkey}' must be a boolean")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Arak topic packs and flows.")
    parser.add_argument(
        "--strict-age",
        action="store_true",
        help="Fail instead of warning when instagram.handles[].last_verified exceeds 90 days.",
    )
    args = parser.parse_args(argv)

    errors: list[str] = []
    warnings: list[str] = []
    all_pack_files = sorted(PACKS_DIR.glob("*.yaml"))
    template_files = [p for p in all_pack_files if p.name.startswith("_")]
    pack_files = [p for p in all_pack_files if not p.name.startswith("_")]
    flow_files = sorted(FLOWS_DIR.glob("*.yaml"))

    seen_names: dict[str, str] = {}
    for path in pack_files:
        pack_errors, pack_warnings, pack_name = validate_pack(
            path, strict_age=args.strict_age
        )
        errors.extend(pack_errors)
        warnings.extend(pack_warnings)
        if pack_name:
            key = pack_name.lower()
            if key in seen_names:
                errors.append(
                    f"{path.relative_to(ROOT)}: duplicate pack name '{pack_name}' (already in {seen_names[key]})"
                )
            else:
                seen_names[key] = str(path.relative_to(ROOT))

    for path in template_files:
        tmpl_errors, tmpl_warnings, _ = validate_pack(path, strict_age=args.strict_age)
        errors.extend(tmpl_errors)
        warnings.extend(tmpl_warnings)

    for path in flow_files:
        errors.extend(validate_flow(path))

    for warn in warnings:
        print(f"WARNING: {warn}", file=sys.stderr)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    tmpl_note = f" (+ {len(template_files)} template)" if template_files else ""
    print(f"OK: validated {len(pack_files)} packs{tmpl_note} and {len(flow_files)} flows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
