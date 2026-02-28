"""
Batch Extract Example — Extract vendor line items for multiple vendors.

Reads a list of vendors from Excel, runs FBL1N for each one,
and writes all results to an output Excel file.

Supports:
- Checkpoint/resume (crash recovery)
- Parallel execution
- Progress tracking
"""

from sap_pilot import SAPApplication, SessionPool, BatchRunner
from sap_pilot.recipes.fbl1n import FBL1NExtract
from sap_pilot.io.excel import read_excel, write_excel
from sap_pilot.io.dataframe import aggregate_extracted_rows
from sap_pilot.core.popup_handler import PopupHandler
from sap_pilot.utils.logging import setup_logging

setup_logging(level="INFO", log_dir="logs")

# ── Setup ────────────────────────────────────────────────────────
app = SAPApplication.connect()

# Create session pool (reuse sessions across vendors)
pool = SessionPool(app, max_sessions=3)
pool.initialize(pre_create=1)

# Attach popup handler to handle "no data" popups automatically
handler = PopupHandler.default()
for sess in pool._available:
    sess.popup_handler = handler

# ── Load Input Data ──────────────────────────────────────────────
# Excel with columns: vendor, company_code
vendors_df = read_excel("input/vendors.xlsx")
print(f"Loaded {len(vendors_df)} vendors")

# ── Run Batch ────────────────────────────────────────────────────
runner = BatchRunner(pool)
recipe = FBL1NExtract()

results = runner.execute(
    recipe=recipe,
    data=vendors_df,
    on_error="skip_and_log",
    parallel=1,  # Start with 1, increase after testing
    checkpoint_file="checkpoints/fbl1n_run.json",
)

# ── Process Results ──────────────────────────────────────────────
results.print_summary()

# Aggregate all extracted line items into one DataFrame
all_items = aggregate_extracted_rows(results.row_results)

if not all_items.empty:
    write_excel(all_items, "output/vendor_line_items.xlsx")
    print(f"Extracted {len(all_items)} total line items")
else:
    print("No line items extracted")

# ── Cleanup ──────────────────────────────────────────────────────
pool.close_all()
