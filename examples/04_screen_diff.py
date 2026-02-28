"""
Screen Diff Example — See what changed after pressing a button.

Captures before/after snapshots and shows:
- New elements (fields, buttons, popups)
- Removed elements
- Changed values (text fields, status bar)
- New popup windows
"""

from sap_pilot import SAPApplication, inspect_screen
from sap_pilot.discovery.screen_diff import screen_diff
from sap_pilot.utils.logging import setup_logging

setup_logging(level="INFO")

app = SAPApplication.connect()
session = app.connections[0].session(0)

# Navigate to a transaction
session.start_transaction("FBL1N")

# ── Capture BEFORE state ─────────────────────────────────────────
before = inspect_screen(session)
print(f"Before: {len(before)} elements")

# ── Do something ─────────────────────────────────────────────────
session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")
session.press_f8()  # Execute

# ── Capture AFTER state ──────────────────────────────────────────
after = inspect_screen(session)
print(f"After: {len(after)} elements")

# ── See the diff ─────────────────────────────────────────────────
diff = screen_diff(before, after)
diff.print()

# Check specific things
if diff.has_popup:
    print(f"POPUP appeared: {diff.new_windows}")

print(f"\nAdded: {len(diff.added_elements)} elements")
print(f"Removed: {len(diff.removed_elements)} elements")
print(f"Modified: {len(diff.modified_elements)} elements")
