# sap-pilot

Fast SAP GUI Scripting library for batch automation on SAP 6.8+.

Built for finance teams that need to automate SAP transactions at scale — vendor receivables, line item extraction, invoice posting — without fighting the SAP GUI Scripting API directly.

## Why sap-pilot?

| Problem | sap-pilot Solution |
|---------|-------------------|
| Don't know element IDs | `inspect_screen()` — dump all IDs instantly |
| Script crashes, must restart from scratch | `SafeRunner` — pause on error, fix in place, continue |
| Wrong ID, no clue what's right | Fuzzy matching — "Did you mean `ctxtKD_LIFNR-LOW`?" |
| Unexpected popup kills the script | `PopupHandler` — catches every wnd[1]/wnd[2] automatically |
| Processing 200 vendors, crashes at row 87 | `Checkpoint` — resume from row 87, don't restart |
| Need to run faster | `SessionPool` + `parallel` — multiple SAP sessions concurrently |
| SAP 6.8 quirks | Compatibility checker + smart waits (no `time.sleep()`) |

## Quick Start

```python
from sap_pilot import SAPApplication, inspect_screen

# Connect to running SAP GUI
app = SAPApplication.connect()
session = app.connections[0].session(0)

# See every element on screen
tree = inspect_screen(session)
tree.print()

# Navigate and interact
session.start_transaction("FBL1N")
session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")
session.set_text("wnd[0]/usr/ctxtKD_LIFNR-LOW", "0000100123")
session.press_f8()

# Read ALV grid as a DataFrame
df = session.find_alv_grid().to_dataframe()
```

## Architecture

```
Layer 3: Recipes      — Pre-built transaction flows (FBL1N, FBL5N, FB60)
Layer 2: Engine       — Session pool, batch runner, parallel, checkpoint
Layer 1: Core         — COM wrappers (session, elements, popup, ALV, tables)
Layer 0: Discovery    — Inspector, safe runner, recorder, screen diff
```

## Installation

```bash
pip install -e .
```

**Requirements:** Windows, SAP GUI for Windows 6.8+, Python 3.10+, scripting enabled on client and server (`RZ11: sapgui/user_scripting = TRUE`).

## Examples

See the `examples/` directory:

| Example | What it does |
|---------|-------------|
| `01_quickstart.py` | Connect, inspect, navigate, read grid |
| `02_safe_runner.py` | Step-by-step with error recovery |
| `03_batch_extract.py` | Full batch pipeline with Excel I/O |
| `04_screen_diff.py` | Before/after screen comparison |
| `05_recorder.py` | Record manual actions → generate recipe |

## Configuration

Copy `sap_pilot/config/examples/systems.yaml` to `config/systems.yaml` and adjust for your SAP systems. Never commit credentials — use environment variables or Windows Credential Manager.

## License

MIT
