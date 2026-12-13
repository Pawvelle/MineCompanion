"""Deterministic decisions from synthetic Minecraft observations."""

from companion.cooperation import HelpRequest
from companion.schemas import Resource, State
from companion.world import SpatialMemory, StationMemory


def test_quarry_has_a_per_goal_site_budget_and_ore_never_starts_stairs():
    memory = SpatialMemory()
    state = State(
        connected=True,
        username="Test",
        game_session="example",
        dimension="overworld",
        position={"x": 0, "y": 65, "z": 0},
        resources=[Resource(name="stone", position={"x": -7, "y": 66, "z": 1})],
    )
    memory.observe(state)
    assert memory.search("iron_ore", state, underground=True) == ("surface", 2)
    assert memory.search("iron_ore", state, underground=True)[0] == "surface"
    assert memory.search("iron_ore", state, underground=True) is None

    assert memory.search("stone", state, underground=True)[0] == "surface"
    assert memory.search("stone", state, underground=True)[0] == "stairs"
    memory.record_stairs([state.position, {"x": 1, "y": 64, "z": 0}], 0)
    assert memory.search("stone", state, underground=True) is None
    memory.leave_shaft()
    assert memory.search("stone", state, underground=True)[0] == "surface"
    state.position["x"] = 16
    assert memory.search("stone", state, underground=True)[0] == "stairs"
    state.position["x"] = 32
    assert memory.search("stone", state, underground=True) is None


def test_station_vantage_expires_on_dimension_change_and_is_local():
    memory = StationMemory()
    state = State(
        connected=True,
        username="Test",
        game_session="example",
        dimension="overworld",
        position={"x": 3, "y": 65, "z": 5},
        resources=[Resource(name="crafting_table", position={"x": 4, "y": 65, "z": 6})],
    )
    memory.observe(state)
    assert memory.approach("crafting_table", (10, 65, 5)) == (3, 65, 5)
    assert memory.approach("crafting_table", (25, 65, 5)) is None
    state.dimension = "the_nether"
    state.resources.clear()
    memory.observe(state)
    assert memory.approach("crafting_table", (10, 65, 5)) is None


def test_recovery_requires_real_progress_and_usable_durability():
    state = State(connected=True, username="Test", food=5, health=10)
    pick = HelpRequest("tool", "raw_iron", ("stone_pickaxe",))
    state.inventory = [{"name": "stone_pickaxe", "count": 1, "durability_remaining": 4}]
    assert not pick.can_resume(state, "Steve")
    state.inventory[0]["durability_remaining"] = 30
    assert pick.can_resume(state, "Steve")
    materials = HelpRequest("materials", "chest", ("oak_planks",), 2, minimum_count=8)
    state.inventory = [{"name": "oak_planks", "count": 6}]
    assert not materials.can_resume(state, "Steve")
    state.inventory[0]["count"] = 8
    assert materials.can_resume(state, "Steve")
    assert not HelpRequest("safety").can_resume(state, "Steve")
    state.food = 15
    assert HelpRequest("safety").can_resume(state, "Steve")


def test_stair_continuations_require_matching_position_material_and_safe_geometry():
    memory = SpatialMemory()
    start = {"x": 0, "y": 64, "z": 0}
    end = {"x": 1, "y": 63, "z": 0}
    below = {"x": 0, "y": 63, "z": 0}
    memory.record_stairs([start, below], 0, target="stone")
    assert memory.shaft_entry is None
    memory.record_stairs([start, end], 0, target="stone")
    assert memory.extend_shaft("stone") is None
    memory.last_cell = (1, 63, 0)
    assert memory.extend_shaft("andesite") is None
    assert memory.extend_shaft("stone") == ("stairs", 0)
    assert memory.extend_shaft("stone") is None
    memory.record_stairs([start, end], 0, target="stone")
    assert memory.extend_shaft("stone") is None
    assert memory.shaft_trail == [(0, 64, 0), (1, 63, 0)]
