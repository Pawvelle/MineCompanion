"""Synthetic asset index. No proprietary language file is stored in this project."""

import hashlib
import json

from companion.localization import installed_names
from companion.mcdata import GameData


def test_optional_index_and_longest_catalog_match(tmp_path, monkeypatch):
    assert installed_names(tmp_path) == {}
    index = tmp_path / "indexes"
    index.mkdir()
    payload = json.dumps(
        {"block.minecraft.chest": "示例桶", "item.minecraft.not_in_catalog": "无效条目"}
    ).encode()
    digest = hashlib.sha1(payload, usedforsecurity=False).hexdigest()
    source = tmp_path / "objects" / digest[:2] / digest
    source.parent.mkdir(parents=True)
    source.write_bytes(payload)
    metadata = {"objects": {"minecraft/lang/zh_cn.json": {"hash": digest}}}
    (index / "test.json").write_text(json.dumps(metadata))
    monkeypatch.setenv("MINECOMPANION_ASSETS", str(tmp_path))
    items = [
        {"id": i, "name": key, "displayName": key, "stackSize": 64}
        for i, key in enumerate(["chest", "bucket"], start=1)
    ]
    data = GameData(items, [], {}, [], version="test")
    assert data.labels == {"chest": "示例桶"}
    assert data.resolve_item_alias("示例桶") == ["chest"]
    assert data.resolve_item_alias("示例桶和桶") == ["chest", "bucket"]
    source.write_bytes(payload + b" ")
    assert not installed_names(tmp_path)
