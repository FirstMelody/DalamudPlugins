"""Publish only versions explicitly listed by the plugin release pipeline."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

INDEX = Path(__file__).with_name("pluginmaster.json")
SPECS = {
    "LithiumXIV": {
        "repo": "LithiumXIV",
        "source": "repo.json",
        "tag_parts": 3,
        "asset": "LithiumXIV.zip",
    },
    "SodiumXIV": {
        "repo": "SodiumXIV",
        "source": "repo.json",
        "tag_parts": 3,
        "asset": "SodiumXIV.zip",
    },
    "vnavmesh": {
        "repo": "NavexBridge",
        "source": "release:pluginmaster.json",
        "tag_parts": 4,
        "asset": "NavexBridge-{version}.zip",
    },
    "MappingTheRealm": {
        "repo": "NavexBridge",
        "source": "release:pluginmaster.json",
        "tag_prefix": "mtr-v",
        "tag_parts": 4,
        "asset": "NavexBridge-MTR-{version}.zip",
    },
}
PLUGINS = tuple(SPECS)
# The legacy three-entry index remains valid until the first MTR release.
LEGACY = set(PLUGINS) - {"MappingTheRealm"}


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def download(url, dest):
    subprocess.run(
        ["curl", "-fsSL", "--retry", "2", "--max-time", "180", "--proto", "=https", "-o", str(dest), url],
        check=True,
    )


def verify_asset(path, asset, label):
    with path.open("rb") as f:
        digest = "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
    if digest != asset["digest"] or path.stat().st_size != asset["size"]:
        raise ValueError(f"Asset hash or size mismatch for {label}")


def version(item):
    value = item["AssemblyVersion"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", value):
        raise ValueError(f"Unexpected assembly version {value}")
    return tuple(map(int, value.split(".")))


def catalog(entries):
    items = {entry["InternalName"]: entry for entry in entries}
    if len(items) != len(entries) or set(items) not in (LEGACY, set(PLUGINS)):
        raise ValueError("Unexpected, missing or duplicate plugin")
    return items


def validate(name, entry, previous):
    spec = SPECS[name]
    number = version(entry)
    if spec["tag_parts"] == 3 and number[3] != 0:
        raise ValueError(f"Unexpected assembly version {entry['AssemblyVersion']}")
    if previous and number < version(previous):
        raise ValueError(f"Refusing rollback of {name}")
    repo = f"FirstMelody/{spec['repo']}"
    tag = spec.get("tag_prefix", "v") + ".".join(map(str, number[:spec["tag_parts"]]))
    asset_name = spec["asset"].format(version=entry["AssemblyVersion"])
    url = f"https://github.com/{repo}/releases/download/{tag}/{asset_name}"
    if (entry["DownloadLinkInstall"] != url or entry["DownloadLinkUpdate"] != url
            or entry["RepoUrl"] != f"https://github.com/{repo}"
            or entry["InternalName"] != name or entry["Name"] != name):
        raise ValueError(f"Unexpected source for {name}")
    release = github(f"repos/{repo}/releases/tags/{tag}")
    asset, = [a for a in release["assets"] if a["name"] == asset_name]
    if (release["draft"] or release["tag_name"] != tag or asset["state"] != "uploaded"
            or asset["browser_download_url"] != url):
        raise ValueError(f"Unpublished asset for {name}")
    if previous == entry:
        return
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "plugin.zip"
        download(url, path)
        verify_asset(path, asset, name)
        with ZipFile(path) as package:
            manifest = json.loads(package.read(name + ".json"))
            if package.getinfo(name + ".dll").file_size == 0:
                raise ValueError(f"Empty plugin DLL for {name}")
            for field in ("InternalName", "AssemblyVersion", "DalamudApiLevel", "Name"):
                if manifest[field] != entry[field]:
                    raise ValueError(f"Package mismatch for {name}: {field}")


def fetch_items(name, spec):
    repo = f"FirstMelody/{spec['repo']}"
    if spec["source"] == "repo.json":
        source = github(f"repos/{repo}/contents/repo.json?ref=main")
        return json.loads(base64.b64decode(source["content"]))
    if spec["source"].startswith("release:"):
        asset_name = spec["source"].split(":", 1)[1]
        release = github(f"repos/{repo}/releases/latest")
        if release.get("draft"):
            raise ValueError(f"Unpublished release for {name}")
        asset, = [a for a in release["assets"] if a["name"] == asset_name]
        if asset["state"] != "uploaded":
            raise ValueError(f"Unpublished manifest asset for {name}")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / asset_name
            download(asset["browser_download_url"], path)
            if asset.get("digest"):
                verify_asset(path, asset, name)
            return json.loads(path.read_bytes())
    raise ValueError(f"Unsupported source for {name}: {spec['source']}")


def approved():
    # Each publisher writes only its own repository. The Lithium index also
    # serves legacy users, so its copy of Sodium must never override the publisher.
    entries = []
    sources = {}
    for name, spec in SPECS.items():
        # Both bridges must see the same release, including during publication.
        key = spec["repo"], spec["source"]
        if key not in sources:
            sources[key] = fetch_items(name, spec)
        items = sources[key]
        if not isinstance(items, list):
            raise ValueError(f"Expected an array from {name}")
        matches = [entry for entry in items if entry["InternalName"] == name]
        if name == "MappingTheRealm" and not matches:
            continue
        item, = matches
        entries.append(item)
    return catalog(entries)


def main(index=INDEX):
    current = approved()
    old = catalog(json.loads(index.read_bytes())) if index.exists() else {}
    if old.keys() - current.keys():
        raise ValueError("Refusing to remove a published plugin")
    for name in current:
        validate(name, current[name], old.get(name))
        print(name, current[name]["AssemblyVersion"])
    if old != current:
        output = [current[name] for name in PLUGINS if name in current]
        index.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=Path, default=INDEX)
    main(parser.parse_args().index)
