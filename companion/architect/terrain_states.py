"""Natural preimages supported by the matching 26.1 integrated-server CAS ledger."""

SOIL = frozenset(("dirt", "coarse_dirt", "grass_block[snowy=false]", "grass_block[snowy=true]"))
COVER = frozenset(
    "short_grass fern bush short_dry_grass tall_dry_grass dead_bush dandelion poppy "
    "blue_orchid allium azure_bluet red_tulip orange_tulip white_tulip pink_tulip "
    "oxeye_daisy cornflower lily_of_the_valley tall_grass[half=lower] "
    "tall_grass[half=upper] large_fern[half=upper] large_fern[half=lower]".split()
) | frozenset(f"snow[layers={i}]" for i in range(1, 9))

COVER |= frozenset(
    f"{flower}[half={half}]"
    for flower in ("sunflower", "rose_bush", "peony", "lilac")
    for half in ("lower", "upper")
)
COVER |= frozenset(
    f"{name}[facing={facing},{prop}_amount={n}]"
    for name, prop in (("wildflowers", "flower"), ("leaf_litter", "segment"))
    for facing in ("north", "east", "south", "west")
    for n in range(1, 5)
)


NATURAL = COVER | SOIL


def transition(old: str, new: str, materials: frozenset[str]) -> bool:
    """Restrict both directions. Only the server can attest to ownership on undo."""
    if old == "air" or new == "air":
        other = old if new == "air" else new
        return other in COVER or other in materials
    return (old in NATURAL and new in materials) or (new in NATURAL and old in materials)
