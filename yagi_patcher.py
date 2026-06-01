#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
YagiBrowser Logo Auto-Patcher & Brander
This script automates the complete process of cropping the original logo,
converting it to a 100% compliant multi-size Windows .ico file using FFmpeg,
and deep-patching all Chromium binaries.
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path
from PIL import Image

def get_rcedit_path():
    # 1. Search in local Electron project node_modules
    local_path = Path(r"C:\Users\YAGI\Documents\GitHub\rebuild2\Desktop App\Electron\node_modules\electron-winstaller\vendor\rcedit.exe")
    if local_path.exists():
        return local_path

    # 2. Search in global electron-builder cache
    appdata = os.environ.get('LOCALAPPDATA', '')
    global_path = Path(appdata) / 'electron-builder' / 'Cache' / 'winCodeSign' / 'winCodeSign-2.6.0' / 'rcedit-x64.exe'
    if global_path.exists():
        return global_path

    return None

def patch_logo(png_path):
    print("=" * 60)
    print("        YAGIBROWSER LOGO AUTO-PATCHER & BRANDER        ")
    print("=" * 60)

    png_path = Path(png_path)
    if not png_path.exists():
        print(f"[-] ERROR: Source PNG logo not found at: {png_path}")
        return False

    # 1. Get rcedit path
    rcedit = get_rcedit_path()
    if not rcedit:
        print("[-] ERROR: rcedit.exe not found! Please ensure Electron node_modules is installed.")
        return False
    print(f"[+] Found rcedit: {rcedit}")

    # 2. Setup paths
    # Auto-detect version folder in browsers directory
    browsers_dir = Path(r"C:\Users\YAGI\.cloakbrowser\browsers\yagichrome")
    if not browsers_dir.exists():
        print(f"[-] ERROR: Target directory not found: {browsers_dir}")
        return False

    version_folders = [d for d in browsers_dir.iterdir() if d.is_dir()]
    if not version_folders:
        print("[-] ERROR: No version subdirectories found in browsers folder!")
        return False

    # Pick the latest version directory
    chrome_dir = sorted(version_folders)[-1]
    print(f"[+] Target browser directory: {chrome_dir}")

    # Temporary directory for building icon
    tmp_dir = chrome_dir / "tmp_ico_build"
    os.makedirs(tmp_dir, exist_ok=True)
    temp_ico = chrome_dir / "temp_yagi_logo.ico"

    try:
        # 3. Analyze and Crop PNG
        print("[*] Processing PNG: Cropping and padding to perfect square...")
        img = Image.open(png_path)
        w, h = img.size
        
        # Scan for active logo coordinates (alpha > 10)
        min_x, min_y, max_x, max_y = w, h, 0, 0
        for y in range(h):
            for x in range(w):
                r, g, b, a = img.getpixel((x, y))
                if a > 10:
                    if x < min_x: min_x = x
                    if y < min_y: min_y = y
                    if x > max_x: max_x = x
                    if y > max_y: max_y = y
        
        box = (min_x, min_y, max_x, max_y)
        cropped = img.crop(box)
        
        # Pad to perfect square
        cw, ch = cropped.size
        max_side = max(cw, ch)
        square_img = Image.new("RGBA", (max_side, max_side), (0, 0, 0, 0))
        offset_x = (max_side - cw) // 2
        offset_y = (max_side - ch) // 2
        square_img.paste(cropped, (offset_x, offset_y))

        # 4. Generate multi-size PNG frames for FFmpeg
        print("[*] Resizing frames for maximum compatibility...")
        sizes = [16, 24, 32, 48, 64]
        png_inputs = []
        for s in sizes:
            resized = square_img.resize((s, s), Image.Resampling.LANCZOS)
            out_png = tmp_dir / f"icon_{s}.png"
            resized.save(out_png, "PNG")
            png_inputs.append(out_png)

        # 5. Compile to compliant .ico using FFmpeg
        print("[*] Compiling to compliant ICO using FFmpeg...")
        ffmpeg_cmd = ["ffmpeg", "-y"]
        for p in png_inputs:
            ffmpeg_cmd.extend(["-i", str(p)])
        for i in range(len(sizes)):
            ffmpeg_cmd.extend(["-map", f"{i}:v"])
        ffmpeg_cmd.append(str(temp_ico))

        subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(tmp_dir)
        print("[+] Standard ICO file compiled successfully!")

        # 6. Deep-patch binary targets using rcedit
        targets = [
            chrome_dir / "chrome.exe",
            chrome_dir / "yagi_chrome.exe",
            chrome_dir / "yagichrome.exe",
            chrome_dir / "chrome_proxy.exe",
            chrome_dir / "chrome.dll"
        ]

        print("[*] Patching binary executable resources and brand names...")
        version_strings = {
            "FileDescription": "YagiBrowser",
            "ProductName": "YagiBrowser",
            "CompanyName": "YagiLogin",
            "LegalCopyright": "Copyright (C) 2026 YagiLogin",
            "InternalName": "yagichrome.exe",
            "OriginalFilename": "yagichrome.exe"
        }
        for t in targets:
            if t.exists():
                # Set Icon
                subprocess.run([str(rcedit), str(t), "--set-icon", str(temp_ico)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                # Set Version Strings (only for .exe files)
                if t.suffix == ".exe":
                    for key, val in version_strings.items():
                        subprocess.run([str(rcedit), str(t), "--set-version-string", key, val], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"  [✓] Patched and Branded {t.name}")

        # Update VisualElements icon
        ve_dir = chrome_dir / "VisualElements"
        os.makedirs(ve_dir, exist_ok=True)
        shutil.copy2(str(temp_ico), str(ve_dir / "browser_logo.ico"))
        print("  [✓] Updated VisualElements/browser_logo.ico")

        # Cleanup temp ICO in version folder
        if temp_ico.exists():
            os.remove(temp_ico)

        print("[+] Deep-patching completed successfully!")
        
        # 7. Clear Windows Explorer Icon Cache
        print("[*] Cleaning Windows Explorer icon cache...")
        icon_cache = Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft' / 'Windows' / 'Explorer' / 'IconCache.db'
        thumbcache_dir = icon_cache.parent
        
        for cache_file in thumbcache_dir.glob('iconcache_*.db'):
            try:
                cache_file.unlink()
            except Exception:
                pass
        if icon_cache.exists():
            try:
                icon_cache.unlink()
            except Exception:
                pass
        print("[✓] Cleaned cache registry entries.")
        print("=" * 60)
        print(" SUCCESS: YagiBrowser successfully branded and standard!")
        print("=" * 60)
        return True

    except Exception as e:
        print(f"[-] ERROR occurred during patching: {e}")
        # Cleanup if error
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        if temp_ico.exists():
            os.remove(temp_ico)
        return False

if __name__ == "__main__":
    # If a path to logo is provided as argument, use it; otherwise look for default goc.png
    logo_path = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\YAGI\Documents\GitHub\rebuild2\Desktop App\Electron\resources\backend\resources\goc.png"
    patch_logo(logo_path)
