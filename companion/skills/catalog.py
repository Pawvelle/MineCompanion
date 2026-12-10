"""Explicit allowlist maintained alongside the matching Bridge action modules."""

from ..registry import SkillRegistry
from . import collect, craft, eat, explore, give, navigation, smelt
from .basic import basic_registry


def create_registry() -> SkillRegistry:
    registry = basic_registry()
    navigation.register(registry)
    collect.register(registry)
    craft.register(registry)
    smelt.register(registry)
    give.register(registry)
    eat.register(registry)
    explore.register(registry)
    return registry
