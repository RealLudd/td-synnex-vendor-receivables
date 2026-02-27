"""
Screenshot utility — Capture SAP GUI window state on demand.

Auto-screenshots on errors are invaluable for debugging.
Also useful for audit trails and documentation.

Uses SAP GUI's built-in capabilities when available,
falls back to Windows screen capture.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def take_screenshot(
    session,
    filepath: str,
    window: str = "wnd[0]",
) -> Optional[str]:
    """
    Take a screenshot of the SAP GUI window.

    Tries multiple methods in order:
    1. SAP GUI HardCopy (if available)
    2. Windows API via win32gui (fallback)
    3. PIL/Pillow ImageGrab (last resort)

    Args:
        session: Raw GuiSession COM object (or SAPSession.raw)
        filepath: Output file path (.png or .bmp)
        window: Window ID to capture

    Returns:
        The filepath if successful, None otherwise.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Method 1: SAP GUI HardCopy
    try:
        wnd = session.FindById(window)
        wnd.HardCopy(str(path.with_suffix(".bmp")), "bmp")
        logger.debug("Screenshot saved (HardCopy): %s", filepath)
        return str(path)
    except Exception:
        pass

    # Method 2: Windows API
    try:
        return _screenshot_win32(session, filepath, window)
    except Exception:
        pass

    # Method 3: PIL/Pillow full screen grab
    try:
        return _screenshot_pillow(filepath)
    except Exception:
        pass

    logger.warning("Could not take screenshot — all methods failed")
    return None


def _screenshot_win32(session, filepath: str, window: str) -> Optional[str]:
    """Take screenshot using win32gui."""
    import win32gui
    import win32ui
    import win32con

    # Get the SAP window handle
    wnd = session.FindById(window)
    hwnd = wnd.Handle

    # Get window dimensions
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width = right - left
    height = bottom - top

    # Capture
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()

    save_bitmap = win32ui.CreateBitmap()
    save_bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
    save_dc.SelectObject(save_bitmap)
    save_dc.BitBlt((0, 0), (width, height), mfc_dc, (0, 0), win32con.SRCCOPY)

    save_bitmap.SaveBitmapFile(save_dc, filepath)

    # Cleanup
    save_dc.DeleteDC()
    mfc_dc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)

    logger.debug("Screenshot saved (win32): %s", filepath)
    return filepath


def _screenshot_pillow(filepath: str) -> Optional[str]:
    """Take a full-screen screenshot using Pillow."""
    from PIL import ImageGrab

    img = ImageGrab.grab()
    img.save(filepath)
    logger.debug("Screenshot saved (Pillow): %s", filepath)
    return filepath


def auto_screenshot_on_error(
    session,
    prefix: str = "error",
    output_dir: str = "screenshots",
) -> Optional[str]:
    """
    Take an auto-named screenshot for error debugging.

    Generates a timestamped filename to avoid overwriting.
    """
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filepath = f"{output_dir}/{prefix}_{timestamp}.png"
    return take_screenshot(session, filepath)
