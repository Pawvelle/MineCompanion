"""Explicit allowlist maintained alongside the matching Bridge action modules."""

from ..registry import SkillRegistry
from . import navigation
from .basic import basic_registry


def create_registry() -> SkillRegistry:
    registry = basic_registry()
    navigation.register(registry)
    return registry
