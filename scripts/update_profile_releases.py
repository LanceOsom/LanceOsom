"""Refresh only generated release links in the public profile README (stdlib only)."""

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

PROJECTS = {
    "alon": "LanceOsom/alon",
    "cursorpop": "LanceOsom/CursorPop",
    "commitchisel": "LanceOsom/commitchisel",
    "pc05": "LanceOsom/pc05-g7-re-notes",
    "agentup": "LanceOsom/agentup",
    "butler": "LanceOsom/butler-win",
}
TAG = re.compile(
    r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?"
)
MARKER = re.compile(r"<!-- profile-release:([a-z0-9-]+):(begin|end) -->")
MAX_BYTES = 4 * 1024 * 1024


def fetch_json(path):
    url = "https://api.github.com/" + path
    request = Request(
        url,
        headers={
            "User-Agent": "LanceOsom-public-profile-release-sync",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urlopen(request, timeout=20) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected API redirect")
        if 'rel="next"' in response.headers.get("Link", ""):
            raise ValueError("Release list exceeds audited page limit")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("API response exceeds limit")
    return json.loads(raw)


def latest_public_link(repo, fetch=fetch_json):
    metadata = fetch(f"repos/{repo}")
    if (
        not isinstance(metadata, dict)
        or metadata.get("full_name") != repo
        or metadata.get("private") is not False
        or metadata.get("visibility") != "public"
        or metadata.get("html_url") != f"https://github.com/{repo}"
    ):
        raise ValueError(f"Repository not verified public: {repo}")
    releases = fetch(f"repos/{repo}/releases?per_page=100")
    if not isinstance(releases, list):
        raise TypeError(f"Invalid release list: {repo}")
    published = []
    for item in releases:
        if not isinstance(item, dict) or type(item.get("draft")) is not bool:
            raise ValueError(f"Invalid release metadata: {repo}")
        if item["draft"]:
            continue
        tag = item.get("tag_name")
        url = f"https://github.com/{repo}/releases/tag/{tag}"
        if (
            not isinstance(tag, str)
            or not TAG.fullmatch(tag)
            or item.get("html_url") != url
            or type(item.get("prerelease")) is not bool
            or type(item.get("id")) is not int
            or item["id"] <= 0
        ):
            raise ValueError(f"Invalid published release metadata: {repo}")
        date = dt.datetime.strptime(item["published_at"], "%Y-%m-%dT%H:%M:%SZ")
        label = tag + (" preview" if item["prerelease"] else "")
        published.append((date, item["id"], f" [{label}]({url})."))
    return max(published)[2] if published else ""


def refresh(text, fetch=fetch_json):
    expected = {(slug, edge) for slug in PROJECTS for edge in ("begin", "end")}
    markers = MARKER.findall(text)
    if set(markers) != expected or len(markers) != len(expected):
        raise ValueError("Missing, duplicate or unknown release markers")
    for slug, repo in PROJECTS.items():
        begin = f"<!-- profile-release:{slug}:begin -->"
        end = f"<!-- profile-release:{slug}:end -->"
        pattern = re.escape(begin) + r"[^\r\n]*?" + re.escape(end)
        if len(re.findall(pattern, text)) != 1:
            raise ValueError(f"Invalid marker span: {slug}")
        link = latest_public_link(repo, fetch)
        text = re.sub(
            pattern, lambda _, replacement=begin + link + end: replacement, text
        )
    return text


def update_file(path=Path("README.md"), fetch=fetch_json):
    original = path.read_bytes()
    updated = refresh(original.decode("utf-8"), fetch).encode("utf-8")
    if updated == original:
        return False
    path.write_bytes(updated)
    return True


if __name__ == "__main__":
    try:
        changed = update_file()
    except (ValueError, TypeError, KeyError, OSError) as exc:
        sys.stderr.write(f"Profile release sync stopped: {type(exc).__name__}\n")
        raise SystemExit(1) from None
    sys.stdout.write(
        (
            "README candidate changed"
            if changed
            else "Profile release links already current"
        )
        + "\n"
    )
