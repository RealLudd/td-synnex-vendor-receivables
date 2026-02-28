"""
Quick Start — Your first SAP GUI automation with sap_pilot.

Prerequisites:
1. SAP GUI for Windows installed (6.8+)
2. SAP GUI running with an active session
3. Scripting enabled (client + server side)
4. Python 3.10+ with pywin32

Run this script while SAP GUI is open and logged in.
"""

from sap_pilot import SAPApplication, inspect_screen
from sap_pilot.utils.logging import setup_logging

# Set up logging so you can see what's happening
setup_logging(level="INFO", log_dir="logs")

# ── Step 1: Connect to SAP GUI ──────────────────────────────────
app = SAPApplication.connect()
print(f"Connected to SAP GUI: {app}")

# Get the first available session (assumes you're already logged in)
conn = app.connections[0]
session = conn.session(0)
print(f"Session: {session}")

# ── Step 2: Inspect the current screen ──────────────────────────
# This is the most useful development tool — see all element IDs
tree = inspect_screen(session)
tree.print()

# Find specific element types
print("\nText fields on this screen:")
for field in tree.find_text_fields():
    print(f"  {field.id}  text={field.text!r}")

print("\nButtons on this screen:")
for btn in tree.find_buttons():
    print(f"  {btn.id}  text={btn.text!r}")

# ── Step 3: Navigate to a transaction ────────────────────────────
session.start_transaction("FBL1N")

# Inspect the FBL1N selection screen
tree = inspect_screen(session)
tree.print()

# ── Step 4: Fill in fields ───────────────────────────────────────
session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")  # Company code
session.set_text("wnd[0]/usr/ctxtKD_LIFNR-LOW", "0000100123")  # Vendor
session.select_radio("wnd[0]/usr/radX_OPSEL")  # Open items

# ── Step 5: Execute ──────────────────────────────────────────────
session.press_f8()

# Check status bar
sbar = session.status_bar
print(f"\nStatus: [{sbar.message_type}] {sbar.text}")

if not sbar.has_error():
    # Try to read the ALV grid
    try:
        grid = session.find_alv_grid()
        print(f"\nGrid: {grid.row_count} rows × {grid.column_count} columns")
        print(f"Columns: {grid.column_names[:10]}")

        # Read first 5 rows
        for i in range(min(5, grid.row_count)):
            row = grid.read_row(i)
            print(f"  Row {i}: {dict(list(row.items())[:5])}")

        # Or get everything as a DataFrame
        df = grid.to_dataframe()
        print(f"\nDataFrame shape: {df.shape}")
        print(df.head())

    except Exception as exc:
        print(f"Could not read grid: {exc}")
