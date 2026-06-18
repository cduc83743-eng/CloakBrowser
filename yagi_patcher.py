#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YagiBrowser Logo Auto-Patcher & Brander
========================================
Automates the complete process of:
  1. Cropping/padding the source logo PNG (goc.png) to a perfect square
  2. Converting to a Windows-standard multi-size .ico file using Pillow
     (FFmpeg is used as fallback if Pillow's ICO support is unavailable)
  3. Deep-patching all Chromium binaries with rcedit:
     - Embeds the new icon into chrome.exe, yagichrome.exe, chrome_proxy.exe,
       chrome.dll
     - Overrides FileDescription, ProductName, CompanyName, InternalName,
       OriginalFilename, LegalCopyright version strings
  4. Clears Windows Explorer icon cache so changes are immediately visible

Usage:
    python yagi_patcher.py [path/to/goc.png]

    If no path is provided, the script tries the default location:
        C:\\Users\\YAGI\\Documents\\GitHub\\rebuild2\\Desktop App\\Electron\\resources\\backend\\resources\\goc.png

Requirements:
    pip install Pillow
    rcedit-x64.exe must be on PATH or reachable via one of the search paths below.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("yagi_patcher")

# ── Constants ─────────────────────────────────────────────────────────────────
YAGI_VERSION_STRINGS: dict[str, str] = {
    "FileDescription":  "YagiBrowser",
    "ProductName":      "YagiBrowser",
    "CompanyName":      "YagiLogin",
    "LegalCopyright":   "Copyright (C) 2026 YagiLogin",
    "InternalName":     "yagichrome.exe",
    "OriginalFilename": "yagichrome.exe",
}

ICO_SIZES: list[tuple[int, int]] = [
    (256, 256),
    (128, 128),
    (64, 64),
    (48, 48),
    (32, 32),
    (24, 24),
    (16, 16),
]

DEFAULT_LOGO_PATH = Path(
    r"C:\Users\YAGI\Documents\GitHub\rebuild2\Desktop App\Electron"
    r"\resources\backend\resources\goc.png"
)

BROWSERS_BASE_DIR = Path(r"C:\Users\YAGI\.cloakbrowser\browsers\yagichrome")


# ── rcedit discovery ──────────────────────────────────────────────────────────

def find_rcedit() -> Optional[Path]:
    """Search for rcedit.exe in known locations; returns Path or None."""
    candidates: list[Path] = [
        # 1. Local Electron node_modules (most common dev setup)
        Path(
            r"C:\Users\YAGI\Documents\GitHub\rebuild2\Desktop App\Electron"
            r"\node_modules\electron-winstaller\vendor\rcedit.exe"
        ),
        # 2. electron-builder global cache
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "electron-builder" / "Cache" / "winCodeSign"
        / "winCodeSign-2.6.0" / "rcedit-x64.exe",
        # 3. Any rcedit.exe on PATH
        shutil.which("rcedit-x64.exe") or "",      # type: ignore[arg-type]
        shutil.which("rcedit.exe") or "",           # type: ignore[arg-type]
        # 4. Same directory as this script
        Path(__file__).parent / "rcedit-x64.exe",
        Path(__file__).parent / "rcedit.exe",
    ]

    for c in candidates:
        p = Path(c) if c else None
        if p and p.exists():
            log.info("[rcedit] Found at: %s", p)
            return p

    return None


# ── ICO generation ────────────────────────────────────────────────────────────

def generate_ico_pillow(png_path: Path, ico_path: Path) -> bool:
    """Generate a multi-size ICO using Pillow. Returns True on success."""
    try:
        from PIL import Image
    except ImportError:
        log.warning("Pillow not installed. Run: pip install Pillow")
        return False

    log.info("[ico] Opening source PNG: %s", png_path)
    img = Image.open(png_path).convert("RGBA")
    w, h = img.size

    # Determine tight bounding box of non-transparent pixels
    min_x, min_y, max_x, max_y = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            _r, _g, _b, a = img.getpixel((x, y))
            if a > 10:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)

    if max_x <= min_x or max_y <= min_y:
        log.error("[ico] Source PNG appears to be entirely transparent.")
        return False

    cropped = img.crop((min_x, min_y, max_x + 1, max_y + 1))
    cw, ch = cropped.size
    side = max(cw, ch)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(cropped, ((side - cw) // 2, (side - ch) // 2))

    log.info("[ico] Resizing to %d sizes...", len(ICO_SIZES))
    frames = [square.resize(s, Image.Resampling.LANCZOS) for s in ICO_SIZES]

    frames[0].save(
        ico_path,
        format="ICO",
        append_images=frames[1:],
        sizes=ICO_SIZES,
    )
    log.info("[ico] ICO written: %s", ico_path)
    return True


def generate_ico_ffmpeg(png_path: Path, ico_path: Path) -> bool:
    """Fallback: generate ICO using FFmpeg (if available). Returns True on success."""
    if not shutil.which("ffmpeg"):
        return False

    try:
        from PIL import Image
        import tempfile

        img = Image.open(png_path).convert("RGBA")
        w, h = img.size
        side = max(w, h)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(img, ((side - w) // 2, (side - h) // 2))

        tmp = Path(tempfile.mkdtemp())
        ffmpeg_cmd = ["ffmpeg", "-y"]
        ffmpeg_inputs: list[str] = []
        sizes = [16, 24, 32, 48, 64]
        for s in sizes:
            out = tmp / f"icon_{s}.png"
            square.resize((s, s), Image.Resampling.LANCZOS).save(out)
            ffmpeg_cmd.extend(["-i", str(out)])
            ffmpeg_inputs.append(str(out))
        for i in range(len(sizes)):
            ffmpeg_cmd.extend(["-map", f"{i}:v"])
        ffmpeg_cmd.append(str(ico_path))

        subprocess.run(ffmpeg_cmd, check=True, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
        log.info("[ico] FFmpeg ICO written: %s", ico_path)
        return True
    except Exception as exc:
        log.warning("[ico] FFmpeg fallback failed: %s", exc)
        return False


# ── Binary patching ───────────────────────────────────────────────────────────

def patch_binary(
    rcedit: Path,
    binary: Path,
    ico_path: Optional[Path] = None,
    *,
    embed_icon: bool = True,
    embed_version: bool = True,
) -> bool:
    """Patch a single binary with rcedit. Returns True if all operations succeeded."""
    if not binary.exists():
        log.debug("[rcedit] Skipping (not found): %s", binary)
        return True  # non-fatal

    success = True

    if embed_icon and ico_path and ico_path.exists():
        result = subprocess.run(
            [str(rcedit), str(binary), "--set-icon", str(ico_path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            log.warning("[rcedit] Icon embed failed for %s: %s", binary.name, result.stderr.strip())
            success = False
        else:
            log.info("[rcedit] ✓ Icon embedded: %s", binary.name)
    elif embed_icon:
        log.debug("[rcedit] No ICO available for %s, skipping icon.", binary.name)

    if embed_version and binary.suffix.lower() == ".exe":
        for key, val in YAGI_VERSION_STRINGS.items():
            result = subprocess.run(
                [str(rcedit), str(binary), "--set-version-string", key, val],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                log.warning(
                    "[rcedit] Version string '%s' failed for %s: %s",
                    key, binary.name, result.stderr.strip(),
                )
                success = False
        if success:
            log.info("[rcedit] ✓ Version strings embedded: %s", binary.name)

    return success


# ── Icon cache cleanup ────────────────────────────────────────────────────────

def clear_icon_cache() -> None:
    """Remove Windows Explorer icon cache so new icons are shown immediately."""
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    explorer_dir = local_app / "Microsoft" / "Windows" / "Explorer"

    if not explorer_dir.exists():
        return

    cleared = 0
    for pattern in ("iconcache_*.db", "thumbcache_*.db"):
        for f in explorer_dir.glob(pattern):
            try:
                f.unlink()
                cleared += 1
            except PermissionError:
                log.debug("[cache] Cannot remove (in use): %s", f.name)

    icon_db = explorer_dir / "IconCache.db"
    if icon_db.exists():
        try:
            icon_db.unlink()
            cleared += 1
        except PermissionError:
            pass

    log.info("[cache] Removed %d icon cache file(s).", cleared)


# ── Main ──────────────────────────────────────────────────────────────────────

def patch_logo(png_path: str | Path) -> bool:
    """
    Full patching pipeline:
      1. Validate inputs
      2. Discover target directory (auto-selects latest version folder)
      3. Generate ICO from source PNG
      4. Patch all binaries with rcedit
      5. Clear icon cache

    Returns True on success, False if a fatal error occurred.
    """
    print("=" * 62)
    print("       YAGIBROWSER LOGO AUTO-PATCHER & BRANDER       ")
    print("=" * 62)

    png_path = Path(png_path)

    # ── Validate source PNG ────────────────────────────────────────
    if not png_path.exists():
        log.error("Source PNG not found: %s", png_path)
        return False
    log.info("Source PNG: %s", png_path)

    # ── Validate rcedit ────────────────────────────────────────────
    rcedit = find_rcedit()
    if not rcedit:
        log.error(
            "rcedit.exe not found. Install it via:\n"
            "  npm install electron-winstaller\n"
            "  OR download from https://github.com/electron/rcedit/releases\n"
            "  and place rcedit-x64.exe next to this script."
        )
        return False

    # ── Locate target browser directory ───────────────────────────
    if not BROWSERS_BASE_DIR.exists():
        log.error("Browser base directory not found: %s", BROWSERS_BASE_DIR)
        log.error(
            "Ensure CloakBrowser v146 is installed and the yagichrome profile exists."
        )
        return False

    version_dirs = sorted(
        [d for d in BROWSERS_BASE_DIR.iterdir() if d.is_dir()],
        key=lambda d: d.name,
    )
    if not version_dirs:
        log.error("No version subdirectories found in: %s", BROWSERS_BASE_DIR)
        return False

    chrome_dir = version_dirs[-1]
    log.info("Target browser directory: %s", chrome_dir)

    # ── Generate ICO ───────────────────────────────────────────────
    ico_path = chrome_dir / "yagichrome_temp.ico"

    ico_ok = generate_ico_pillow(png_path, ico_path)
    if not ico_ok:
        log.info("Pillow ICO failed; trying FFmpeg fallback...")
        ico_ok = generate_ico_ffmpeg(png_path, ico_path)
    if not ico_ok:
        log.warning("Could not generate ICO. Binaries will be patched without icon.")
        ico_path = None  # type: ignore[assignment]

    # ── Patch binaries ─────────────────────────────────────────────
    targets: list[tuple[Path, bool]] = [
        # (path, embed_version_strings)
        (chrome_dir / "chrome.exe",        True),
        (chrome_dir / "yagichrome.exe",    True),
        (chrome_dir / "yagi_chrome.exe",   True),
        (chrome_dir / "chrome_proxy.exe",  True),
        (chrome_dir / "chrome.dll",        False),  # DLL: icon only
    ]

    all_ok = True
    for target, do_version in targets:
        ok = patch_binary(
            rcedit, target, ico_path,
            embed_icon=True,
            embed_version=do_version,
        )
        if not ok:
            all_ok = False

    # ── VisualElements icon ────────────────────────────────────────
    if ico_path:
        ve_dir = chrome_dir / "VisualElements"
        ve_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ico_path, ve_dir / "browser_logo.ico")
        log.info("[icon] ✓ VisualElements/browser_logo.ico updated")

    # ── Cleanup temp ICO ───────────────────────────────────────────
    if ico_path and ico_path.exists():
        ico_path.unlink(missing_ok=True)

    # ── Clear icon cache ───────────────────────────────────────────
    log.info("Clearing Windows Explorer icon cache...")
    clear_icon_cache()

    print("=" * 62)
    if all_ok:
        print("  SUCCESS: YagiBrowser successfully branded!")
    else:
        print("  PARTIAL: Some steps failed — check warnings above.")
    print("=" * 62)
    return all_ok


if __name__ == "__main__":
    logo_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOGO_PATH
    success = patch_logo(logo_path)
    sys.exit(0 if success else 1)
