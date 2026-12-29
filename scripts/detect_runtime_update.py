#!/usr/bin/env python3
"""决定 runtime 工作流是否应该构建并发布新的 dsh 运行包。"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cmd"))

import payload


NPM_REGISTRY = "https://registry.npmjs.org/@deepseek-ai/dsh"
RELEASES_API = "https://api.github.com/repos/" + payload.REPO + "/releases?per_page=100"


def fetch_json(url, token=None):
    headers = {"Accept": "application/json", "User-Agent": "dsh-fnos-runtime"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def is_supported(version):
    try:
        payload.version_key(version, 1)
    except ValueError:
        return False
    return True


def choose_channel(current_version, tags):
    override = os.environ.get("DSH_NPM_TAG", "").strip()
    if override:
        return override
    if "-rc." in current_version and is_supported(tags.get("next", "")):
        return "next"
    return "latest"


def latest_published_runtime(token):
    best = None
    for release in fetch_json(RELEASES_API, token):
        if release.get("draft"):
            continue
        match = payload.TAG.fullmatch(release.get("tag_name", ""))
        if not match:
            continue
        version = match["version"]
        revision = int(match["revision"])
        asset_name = f"dsh-payload-{version}-x86.tar.gz"
        assets = {
            asset["name"]: asset
            for asset in release.get("assets", [])
            if asset.get("state") == "uploaded"
        }
        if asset_name not in assets or asset_name + ".sha256" not in assets:
            continue
        key = payload.version_key(version, revision)
        if best is None or key > best[0]:
            best = (key, version, revision)
    return best


def write_outputs(path, values):
    lines = [f"{key}={value}" for key, value in values.items()]
    if path:
        with open(path, "a", encoding="utf-8") as output:
            output.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", default="schedule", choices=["schedule", "workflow_dispatch"])
    parser.add_argument("--revision", default="1")
    parser.add_argument("--publish", default="false")
    parser.add_argument("--force-current", action="store_true")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    package = json.loads((ROOT / "app/server/package.json").read_text(encoding="utf-8"))
    current_version = package["dependencies"]["@deepseek-ai/dsh"]
    payload.version_key(current_version, 1)

    publish_requested = args.publish.lower() == "true"
    if args.event == "workflow_dispatch" and args.force_current:
        revision = int(args.revision)
        payload.version_key(current_version, revision)
        write_outputs(
            args.output,
            {
                "build": "true",
                "version": current_version,
                "revision": revision,
                "tag": f"runtime-v{current_version}-r{revision}",
                "auto_update": "false",
                "publish": str(publish_requested).lower(),
            },
        )
        return

    npm_data = fetch_json(NPM_REGISTRY)
    tags = npm_data.get("dist-tags", {})
    channel = choose_channel(current_version, tags)
    target_version = tags.get(channel, "")
    if not is_supported(target_version):
        target_version = tags.get("latest", "")
    if not is_supported(target_version):
        raise RuntimeError("上游 npm 没有可用的 dsh 版本")

    print(
        f"channel={channel} current={current_version} target={target_version}",
        file=sys.stderr,
    )

    if payload.version_key(target_version, 1) > payload.version_key(current_version, 1):
        version = target_version
        auto_update = "true"
        build = "true"
        revision = 1
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        published = latest_published_runtime(token)
        needs_retry = published is None or (
            payload.version_key(current_version, 1) > payload.version_key(published[1], 1)
        )
        version = current_version
        auto_update = "false"
        build = "true" if needs_retry else "false"
        revision = 1

    write_outputs(
        args.output,
        {
            "build": build,
            "version": version,
            "revision": revision,
            "tag": f"runtime-v{version}-r{revision}",
            "auto_update": auto_update,
            "publish": "true" if args.event == "schedule" else str(publish_requested).lower(),
        },
    )


if __name__ == "__main__":
    main()
