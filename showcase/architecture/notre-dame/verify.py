"""Verify historical blueprints, replay B5 offline and decode the archived views."""

import asyncio
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtGui import QImage

from companion.architect.agent import Architect
from companion.architect.archive import Archive
from companion.architect.atelier import selection
from companion.architect.blueprint import Blueprint
from companion.architect.formats import decode, encode
from companion.controller import ApplicationController

SOURCE = Path(__file__).resolve().parents[3] / "docs/architect/high-fidelity"
VERSION = "916c2594d89fa82ebfc2fa98d1cb95d29cb90139e106fe4bc703c9c752fe9f72"


def require(ok: bool, label: str) -> None:
    if not ok:
        raise ValueError(label)


async def verify(source: Path, archive: Archive) -> dict:
    designs = source / "blueprints"
    recorded = json.loads((source / "views/benchmark.json").read_bytes())["cases"]
    history = {}
    for key in ("iteration-1", "iteration-2", "iteration-3", "iteration-4", "final"):
        raw = (designs / f"{key}.json").read_bytes()
        item = recorded[key]
        checksum = hashlib.sha256(raw).hexdigest()
        require(checksum == item["input"]["sha256"], key)
        original = Blueprint.unpack(json.loads(raw))
        require(original.version == item["version"], key)
        require(original.materials == item["materials"], key)
        history[key] = dict(version=original.version, blocks=len(original.blocks), sha256=checksum)

    require(original.version == VERSION and len(original.blocks) == 130722, "B5")
    require(original.size == (72, 144, 190), "XYZ")
    controller = ApplicationController()
    agent = Architect(controller, archive)
    formats = {}
    for ext in ("nbt", "schem"):
        path = designs / f"paris-144.{ext}"
        project = await agent.prepare("import", str(path), 144, use_site=False)
        restored = await agent.reopen(project.blueprint.version)
        exported = decode(encode(restored.blueprint, sponge=ext == "schem"), path.stem)
        for bp in (project.blueprint, restored.blueprint, exported):
            require(bp.size == original.size and bp.blocks == original.blocks, ext)
        formats[ext] = hashlib.sha256(path.read_bytes()).hexdigest()

    replay = await agent.prepare("landmark", original.name, 144, online=False, use_site=False)
    require(replay.blueprint.version == VERSION and replay.plan is None, "replay")
    reopened = await Architect(controller, Archive(archive.root)).reopen(VERSION)
    require(reopened.blueprint.blocks == original.blocks and reopened.plan is None, "archive")
    meta = reopened.meta
    design = json.loads((source / "design.json").read_bytes())
    require(meta["layout"] == design["layout"] and meta["parts"] == design["parts"], "design")
    require(len(meta["parts"]) == 14 and meta["review"]["passed"], "review")
    covered = set()
    for key, part in meta["parts"].items():
        points = selection(original, meta, key)
        require(covered.isdisjoint(points) and len(points) == part["count"], key)
        require(Counter(original.blocks[p] for p in points) == part["materials"], key)
        covered.update(points)
    require(covered == original.blocks.keys(), "partition")
    images = sorted((source / "views").glob("*.jpg")) + [source / "component-inspector.png"]
    require(len(images) == 78, "image count")
    for path in images:
        require(not QImage(str(path)).isNull(), path.name)
    return dict(
        version=VERSION,
        xyz=original.size,
        blocks=len(original.blocks),
        materials=original.materials,
        components=len(meta["parts"]),
        access=meta["review"]["metrics"]["access"],
        checks=meta["review"]["reference_audit"]["checks"],
        history=history,
        formats_sha256=formats,
        decoded_images=len(images),
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        report = asyncio.run(verify(SOURCE, Archive(Path(tmp))))
        print(json.dumps(report, ensure_ascii=False, indent=2))
