#!/usr/bin/env python3
import hashlib
import io
import json
import os
import plistlib
import re
import urllib.request
import zipfile
from pathlib import Path

REPOSITORY = "jxxghp/MoviePilot-App"
BUNDLE_ID = "com.moviepilot.app"
SOURCE_FILE = Path(__file__).with_name("apps.json")
GITHUB_URL = f"https://github.com/{REPOSITORY}"
DESCRIPTION = "MoviePilot 的 iOS / iPadOS 客户端。"
ICON_PATH = "ios/MoviePilot/Resources/Assets.xcassets/AppIcon.appiconset/AppIcon.png"


def fetch(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def read_ipa(payload):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        manifests = [
            name
            for name in archive.namelist()
            if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", name)
        ]
        if len(manifests) != 1:
            raise ValueError("Expected exactly one main app Info.plist")
        return plistlib.loads(archive.read(manifests[0]))


def main():
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    release = json.loads(
        fetch(f"https://api.github.com/repos/{REPOSITORY}/releases/latest", headers)
    )
    tag = release["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError(f"Unexpected release tag: {tag}")
    asset_name = f"MoviePilot-{tag[1:]}-ios-unsigned.ipa"
    assets = [
        asset
        for asset in release["assets"]
        if asset["name"] == asset_name and asset["state"] == "uploaded"
    ]
    if len(assets) != 1:
        raise ValueError(f"Expected one release asset named {asset_name}")
    asset = assets[0]
    download_url = f"{GITHUB_URL}/releases/download/{tag}/{asset_name}"
    if asset["browser_download_url"] != download_url:
        raise ValueError("Unexpected IPA download URL")
    payload = fetch(download_url)
    sha256 = hashlib.sha256(payload).hexdigest()
    if len(payload) != asset["size"] or asset["digest"] != f"sha256:{sha256}":
        raise ValueError(f"GitHub Release asset verification failed: {asset_name}")
    info = read_ipa(payload)
    if info["CFBundleIdentifier"] != BUNDLE_ID:
        raise ValueError(f"IPA bundle ID changed: {info['CFBundleIdentifier']}")
    if info["CFBundleShortVersionString"] != tag[1:]:
        raise ValueError("Release tag and IPA version do not match")

    icon_url = f"https://raw.githubusercontent.com/{REPOSITORY}/{tag}/{ICON_PATH}"
    source = {
        "name": "MoviePilot",
        "identifier": "com.moviepilot.app.release-source",
        "apps": [
            {
                "name": "MoviePilot",
                "bundleIdentifier": BUNDLE_ID,
                "developerName": "jxxghp",
                "localizedDescription": DESCRIPTION,
                "iconURL": icon_url,
                "versions": [
                    {
                        "version": info["CFBundleShortVersionString"],
                        "date": release["published_at"],
                        "downloadURL": download_url,
                        "size": asset["size"],
                        "minOSVersion": info["MinimumOSVersion"],
                        "localizedDescription": f"发布说明：{release['html_url']}",
                    }
                ],
            }
        ],
    }
    output = json.dumps(source, ensure_ascii=False, indent=2) + "\n"
    if SOURCE_FILE.exists() and SOURCE_FILE.read_text(encoding="utf-8") == output:
        print(f"{tag} already published in {SOURCE_FILE.name}")
        return
    pending = SOURCE_FILE.with_suffix(".json.tmp")
    pending.write_text(output, encoding="utf-8")
    pending.replace(SOURCE_FILE)
    print(f"Wrote {SOURCE_FILE.name} for {tag}")


if __name__ == "__main__":
    main()
