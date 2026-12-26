import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.update_profile_releases import (
    PROJECTS,
    latest_public_link,
    refresh,
    update_file,
)


def public(repo):
    return {
        "full_name": repo,
        "private": False,
        "visibility": "public",
        "html_url": f"https://github.com/{repo}",
    }


def release(repo, tag="v1.2.3", preview=False, date="2026-12-26T00:00:00Z", id=1):
    return {
        "draft": False,
        "prerelease": preview,
        "published_at": date,
        "id": id,
        "tag_name": tag,
        "html_url": f"https://github.com/{repo}/releases/tag/{tag}",
    }


def fixture(releases=None):
    releases = releases or {}
    data = {}
    for repo in PROJECTS.values():
        data[f"repos/{repo}"] = public(repo)
        data[f"repos/{repo}/releases?per_page=100"] = releases.get(repo, [])
    return data.__getitem__


def spans(value=""):
    return (
        "Banner and bio\n"
        + "\n".join(
            f"Row <!-- profile-release:{slug}:begin -->{value}<!-- profile-release:{slug}:end --> extra"
            for slug in PROJECTS
        )
        + "\nSupport text\n"
    )


class ReleaseSyncTests(unittest.TestCase):
    def test_published_preview_and_existing_design(self):
        repo = PROJECTS["agentup"]
        text = refresh(spans(), fixture({repo: [release(repo, "v0.1.0", True)]}))
        self.assertIn(
            "[v0.1.0 preview](https://github.com/LanceOsom/agentup/releases/tag/v0.1.0)",
            text,
        )
        self.assertEqual(
            text.replace(
                " [v0.1.0 preview](https://github.com/LanceOsom/agentup/releases/tag/v0.1.0).",
                "",
            ),
            spans(),
        )

    def test_latest_published_not_draft_or_list_order(self):
        repo = PROJECTS["cursorpop"]
        draft = {"draft": True, "tag_name": "fake"}
        items = [
            release(repo, "v1.0.0", date="2026-12-24T00:00:00Z"),
            draft,
            release(repo, "v1.1.0-rc.1", True, id=2),
        ]
        self.assertIn(
            "v1.1.0-rc.1 preview", latest_public_link(repo, fixture({repo: items}))
        )

    def test_no_release_removes_old_link_only(self):
        self.assertEqual(refresh(spans(" stale"), fixture()), spans())

    def test_private_or_nonmatching_repo_rejected_before_release_fetch(self):
        repo = PROJECTS["agentup"]
        for metadata in [
            dict(public(repo), private=True),
            dict(public(repo), full_name="Another/repo"),
        ]:
            fetch = Mock(return_value=metadata)
            with self.assertRaises(ValueError):
                latest_public_link(repo, fetch)
            fetch.assert_called_once_with(f"repos/{repo}")

    def test_malicious_title_ignored_and_tag_or_url_rejected(self):
        repo = PROJECTS["agentup"]
        item = dict(
            release(repo),
            name="</td><script>bad</script>",
            body="[bad](https://evil.invalid)",
        )
        self.assertNotIn("bad", latest_public_link(repo, fixture({repo: [item]})))
        for bad in [
            dict(item, tag_name="v1.2.3](https://evil.invalid)"),
            dict(item, html_url="https://evil.invalid"),
        ]:
            with self.assertRaises(ValueError):
                latest_public_link(repo, fixture({repo: [bad]}))

    def test_invalid_markers_fail_closed(self):
        with self.assertRaises(ValueError):
            refresh(spans() + "<!-- profile-release:agentup:begin -->", fixture())

    def test_unchanged_and_failed_metadata_never_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "README.md"
            path.write_bytes(spans().encode())
            before = path.stat().st_mtime_ns
            self.assertFalse(update_file(path, fixture()))
            self.assertEqual(path.stat().st_mtime_ns, before)
            with self.assertRaises(ValueError):
                update_file(path, lambda _: {"private": True})
            self.assertEqual(path.read_bytes(), spans().encode())
            self.assertEqual(path.stat().st_mtime_ns, before)


if __name__ == "__main__":
    unittest.main()
