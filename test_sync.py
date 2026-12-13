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

    def test_failing_sync_preserves_both_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pluginmaster.json"
            original = sync.INDEX.read_bytes()
            file.write_bytes(original)
            self.entries[0]["LastUpdate"] += 1
            content = sync.base64.b64encode(json.dumps(self.entries).encode())
            with patch.object(sync, "INDEX", file), \
                    patch.object(sync, "github", return_value={"content": content}), \
                    patch.object(sync, "validate", side_effect=[None, ValueError("invalid")]):
                with self.assertRaises(ValueError):
                    sync.main()
            self.assertEqual(file.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
