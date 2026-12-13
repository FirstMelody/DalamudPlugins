import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sync


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.entries = json.loads(sync.INDEX.read_bytes())

    def test_complete_and_unique(self):
        self.assertEqual(set(sync.catalog(self.entries)), set(sync.PLUGINS))
        for bad in (self.entries[:1], self.entries + self.entries[:1],
                    [self.entries[0], self.entries[0]]):
            with self.assertRaises(ValueError):
                sync.catalog(bad)

    def test_rejects_wrong_target_and_rollback(self):
        for item in self.entries:
            for field in ("DownloadLinkInstall", "DownloadLinkUpdate", "RepoUrl"):
                with self.assertRaises(ValueError):
                    sync.validate(item["InternalName"], {**item, field: "https://example.org"}, item)
            with self.assertRaises(ValueError):
                sync.validate(item["InternalName"], item, {**item, "AssemblyVersion": "9999.0.0.0"})

    def test_parallel_publication(self):
        updated = {**self.entries[1], "AssemblyVersion": "123.4.5.0"}
        responses = [{"content": sync.base64.b64encode(json.dumps(items).encode())}
                     for items in (self.entries, [updated])]
        with patch.object(sync, "github", side_effect=responses):
            current = sync.approved()
        self.assertEqual(current["SodiumXIV"], updated)
        self.assertEqual(current["LithiumXIV"], self.entries[0])
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ("repo.json", "pluginmaster.json")]
            with patch.object(sync, "approved", return_value=current), patch.object(sync, "validate"):
                for file in files:
                    file.write_bytes(sync.INDEX.read_bytes())
                    sync.main(file)
            self.assertEqual(files[0].read_bytes(), files[1].read_bytes())
            self.assertEqual(json.loads(files[0].read_bytes()), [self.entries[0], updated])

    def test_failing_sync_preserves_both_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pluginmaster.json"
            original = sync.INDEX.read_bytes()
            file.write_bytes(original)
            self.entries[0]["LastUpdate"] += 1
            with patch.object(sync, "approved", return_value=sync.catalog(self.entries)), \
                    patch.object(sync, "validate", side_effect=[None, ValueError("invalid")]):
                with self.assertRaises(ValueError):
                    sync.main(file)
            self.assertEqual(file.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
