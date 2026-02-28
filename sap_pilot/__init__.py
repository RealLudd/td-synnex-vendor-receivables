"""
sap_pilot — Fast SAP GUI Scripting library for batch automation.

Designed for SAP GUI 6.8+ with a focus on:
- Fast development (screen inspector, recipe generator)
- Fast runtime (findById, session pooling, parallel execution)
- Fast debugging (safe-run mode, checkpoint/resume, popup handling)

Architecture:
    Layer 0: Discovery & Testing (inspector, safe_runner, recorder)
    Layer 1: Core COM Wrappers (application, connection, session, elements)
    Layer 2: Engine (session_pool, batch_runner, parallel, checkpoint)
    Layer 3: Recipes (pre-built transaction flows)
"""

__version__ = "0.1.0"

from sap_pilot.core.application import SAPApplication
from sap_pilot.core.session import SAPSession
from sap_pilot.core.popup_handler import PopupHandler
from sap_pilot.engine.batch_runner import BatchRunner
from sap_pilot.engine.session_pool import SessionPool
from sap_pilot.discovery.inspector import inspect_screen
from sap_pilot.testing.safe_runner import SafeRunner

__all__ = [
    "SAPApplication",
    "SAPSession",
    "PopupHandler",
    "BatchRunner",
    "SessionPool",
    "inspect_screen",
    "SafeRunner",
]
