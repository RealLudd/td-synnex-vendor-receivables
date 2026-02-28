"""
Safe Runner Example — Step-by-step execution with error recovery.

This is the recommended way to DEVELOP new automations.
Run actions one at a time, fix errors in place, never start over.
"""

from sap_pilot import SAPApplication, SafeRunner
from sap_pilot.utils.logging import setup_logging

setup_logging(level="INFO")

# Connect
app = SAPApplication.connect()
session = app.connections[0].session(0)

# Create safe runner — pauses on any error
safe = SafeRunner(session, pause="on_error")

# Run actions one by one — if any fails, it pauses and helps you fix it
safe.start_transaction("FBL1N")
safe.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")
safe.set_text("wnd[0]/usr/ctxtKD_LIFNR-LOW", "0000100123")
safe.select_radio("wnd[0]/usr/radX_OPSEL")
safe.press_f8()

# If an error occurred, the runner is paused.
# You can inspect the screen:
if safe.is_paused:
    safe.inspect()  # dumps all elements on current screen

    # Fix and continue:
    # safe.fix_and_continue("wnd[0]/usr/ctxtKD_LIFNR-LOW", "0000100456")

    # Or skip the failed step:
    # safe.skip()

# Print summary of all steps
safe.print_summary()
