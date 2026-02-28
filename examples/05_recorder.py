"""
Recorder Example — Generate recipe code by watching your manual actions.

Instead of writing recipes from scratch:
1. Start the recorder
2. Do your actions manually in SAP GUI
3. Call capture() after each action
4. Stop and save the generated recipe

The recorder generates clean Python recipe code with
parameterized fields and status bar checks.
"""

from sap_pilot import SAPApplication
from sap_pilot.discovery.recorder import Recorder
from sap_pilot.utils.logging import setup_logging

setup_logging(level="INFO")

app = SAPApplication.connect()
session = app.connections[0].session(0)

# ── Start Recording ──────────────────────────────────────────────
rec = Recorder(session)
rec.start()

# Now do your actions manually in SAP GUI.
# After each action (filling a field, pressing a button), call:
input("Do your first action in SAP GUI, then press Enter here...")
rec.capture()

input("Do your next action, then press Enter...")
rec.capture()

input("Do another action, then press Enter...")
rec.capture()

# Continue as many times as needed...

# ── Stop and Generate ────────────────────────────────────────────
actions = rec.stop()
print(f"\nRecorded {len(actions)} actions")

# Show the generated code
rec.print_script()

# Save as a recipe file
rec.save_recipe("sap_pilot/recipes/recorded_recipe.py")
