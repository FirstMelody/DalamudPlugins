import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sync


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.entries = json.loads(sync.INDEX.read_bytes())
        self.legacy = [item for item in self.entries if item["InternalName"] in sync.LEGACY]
        url = "https://github.com/FirstMelody/NavexBridge/releases/download/mtr-v2.0.0.0/NavexBridge-MTR-2.0.0.0.zip"
        self.mtr = {**self.legacy[2], "Name": "MappingTheRealm", "InternalName": "MappingTheRealm",
                    "AssemblyVersion": "2.0.0.0", "DownloadLinkInstall": url, "DownloadLinkUpdate": url}

    def test_complete_and_unique(self):
        self.assertEqual(set(sync.catalog(self.legacy)), sync.LEGACY)
        self.assertEqual(set(sync.catalog(self.legacy + [self.mtr])), set(sync.PLUGINS))
        sync.catalog(self.entries)
        for bad in (self.entries[:1], self.entries + self.entries[:1],
                    [self.entries[0], self.entries[0]]):
            with self.assertRaises(ValueError):
                sync.catalog(bad)

    def test_rejects_wrong_target_and_rollback(self):
        for item in self.legacy + [self.mtr]:
            for field in ("DownloadLinkInstall", "DownloadLinkUpdate", "RepoUrl"):
                with self.assertRaises(ValueError):
                    sync.validate(item["InternalName"], {**item, field: "https://example.org"}, item)
            with self.assertRaises(ValueError):
                sync.validate(item["InternalName"], item, {**item, "AssemblyVersion": "9999.0.0.0"})

    def test_parallel_publication(self):
        updated_sodium = {**self.entries[1], "AssemblyVersion": "123.4.5.0"}
        updated_navex = {**self.entries[2], "AssemblyVersion": "0.2.3.0"}
        manifest_bytes = json.dumps([updated_navex]).encode()
        responses = [
            {"content": sync.base64.b64encode(json.dumps(self.entries[:2]).encode())},
            {"content": sync.base64.b64encode(json.dumps([updated_sodium]).encode())},
            {
                "draft": False,
                "assets": [{
                    "name": "pluginmaster.json",
                    "state": "uploaded",
                    "browser_download_url": "https://github.com/FirstMelody/NavexBridge/releases/download/v0.2.3.0/pluginmaster.json",
                    "size": len(manifest_bytes),
                    "digest": "sha256:" + sync.hashlib.sha256(manifest_bytes).hexdigest(),
                }],
            },
        ]

        def fake_download(_url, dest):
            dest.write_bytes(manifest_bytes)

        with patch.object(sync, "github", side_effect=responses), \
                patch.object(sync, "download", side_effect=fake_download):
            current = sync.approved()
        self.assertEqual(current["SodiumXIV"], updated_sodium)
        self.assertEqual(current["LithiumXIV"], self.entries[0])
        self.assertEqual(current["vnavmesh"], updated_navex)
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ("repo.json", "pluginmaster.json")]
            with patch.object(sync, "approved", return_value=current), patch.object(sync, "validate"):
                for file in files:
                    file.write_bytes(json.dumps(self.legacy).encode())
                    sync.main(file)
            self.assertEqual(files[0].read_bytes(), files[1].read_bytes())
            self.assertEqual(
                json.loads(files[0].read_bytes()),
                [self.entries[0], updated_sodium, updated_navex],
            )

    def test_adopt_mtr_from_one_consistent_release(self):
        combined = self.legacy + [self.mtr]
        with patch.object(sync, "fetch_items", side_effect=[
                self.legacy[:2], self.legacy[1:2], combined[2:]]) as fetch:
            current = sync.approved()
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(current, sync.catalog(combined))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pluginmaster.json"
            file.write_bytes(json.dumps(self.legacy).encode())
            with patch.object(sync, "approved", return_value=current), patch.object(sync, "validate") as validate:
                sync.main(file)
                validate.assert_any_call("MappingTheRealm", self.mtr, None)
            original = file.read_bytes()
            self.assertEqual(json.loads(original), combined)
            with patch.object(sync, "approved", return_value=sync.catalog(self.legacy)), self.assertRaises(ValueError):
                sync.main(file)
            self.assertEqual(original, file.read_bytes())

    def test_mtr_requires_its_own_tag_and_package(self):
        url = self.mtr["DownloadLinkInstall"]
        asset = {"name": url.split("/")[-1], "state": "uploaded", "browser_download_url": url}
        with patch.object(sync, "github", return_value={"tag_name": "mtr-v2.0.0.0", "draft": False,
                                                        "assets": [asset]}) as github:
            sync.validate("MappingTheRealm", self.mtr, self.mtr)
            github.assert_called_once_with("repos/FirstMelody/NavexBridge/releases/tags/mtr-v2.0.0.0")
        for wrong in [url.replace("mtr-v", "v"), url.replace("-MTR", "")]:
            with self.assertRaises(ValueError):
                sync.validate("MappingTheRealm", {**self.mtr, "DownloadLinkInstall": wrong,
                                                  "DownloadLinkUpdate": wrong}, None)

    def test_failing_sync_preserves_all_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pluginmaster.json"
            original = sync.INDEX.read_bytes()
            file.write_bytes(original)
            self.entries[0]["LastUpdate"] += 1
            with patch.object(sync, "approved", return_value=sync.catalog(self.entries)), \
                    patch.object(sync, "validate", side_effect=[None, ValueError("invalid"), None]):
                with self.assertRaises(ValueError):
                    sync.main(file)
            self.assertEqual(file.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
