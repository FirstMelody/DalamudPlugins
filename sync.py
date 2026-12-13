"""Publish only versions explicitly listed by the plugin release pipeline."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

INDEX = Path(__file__).with_name("pluginmaster.json")
PLUGINS = ("LithiumXIV", "SodiumXIV")


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def version(item):
    value = item["AssemblyVersion"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\.0", value):
        raise ValueError(f"Unexpected assembly version {value}")
    return tuple(map(int, value.split(".")))


def catalog(entries):
    items = {entry["InternalName"]: entry for entry in entries}
    if len(items) != len(entries) or set(items) != set(PLUGINS):
        raise ValueError("Unexpected, missing or duplicate plugin")
    return items


def validate(name, entry, previous):
    number = version(entry)
    if previous and number < version(previous):
        raise ValueError(f"Refusing rollback of {name}")
    repo = f"FirstMelody/{name}"
    tag = "v" + ".".join(map(str, number[:3]))
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}.zip"
    if (entry["DownloadLinkInstall"] != url or entry["DownloadLinkUpdate"] != url
            or entry["RepoUrl"] != f"https://github.com/{repo}"
            or entry["InternalName"] != name or entry["Name"] != name):
        raise ValueError(f"Unexpected source for {name}")
    release = github(f"repos/{repo}/releases/tags/{tag}")
    asset, = [a for a in release["assets"] if a["name"] == name + ".zip"]
    if (release["draft"] or release["tag_name"] != tag or asset["state"] != "uploaded"
            or asset["browser_download_url"] != url):
        raise ValueError(f"Unpublished asset for {name}")
    if previous == entry:
        return
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "plugin.zip"
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "180",
                        "--proto", "=https", "-o", str(path), url], check=True)
        with path.open("rb") as f:
            digest = "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
        if digest != asset["digest"] or path.stat().st_size != asset["size"]:
            raise ValueError(f"Asset hash or size mismatch for {name}")
        with ZipFile(path) as package:
            manifest = json.loads(package.read(name + ".json"))
            if package.getinfo(name + ".dll").file_size == 0:
                raise ValueError(f"Empty plugin DLL for {name}")
            for field in ("InternalName", "AssemblyVersion", "DalamudApiLevel", "Name"):
                if manifest[field] != entry[field]:
                    raise ValueError(f"Package mismatch for {name}: {field}")


def main():
    source = github("repos/FirstMelody/LithiumXIV/contents/repo.json?ref=main")
    current = catalog(json.loads(base64.b64decode(source["content"])))
    old = catalog(json.loads(INDEX.read_bytes())) if INDEX.exists() else {}
    for name in PLUGINS:
        validate(name, current[name], old.get(name))
        print(name, current[name]["AssemblyVersion"])
    if old != current:
        output = [current[name] for name in PLUGINS]
        INDEX.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
