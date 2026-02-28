"""Discovery & development tools for SAP GUI scripting."""

from sap_pilot.discovery.inspector import inspect_screen, inspect_window, ScreenTree
from sap_pilot.discovery.screen_diff import screen_diff
from sap_pilot.discovery.id_validator import validate_recipe
from sap_pilot.discovery.compatibility import check_compatibility

__all__ = [
    "inspect_screen",
    "inspect_window",
    "ScreenTree",
    "screen_diff",
    "validate_recipe",
    "check_compatibility",
]
