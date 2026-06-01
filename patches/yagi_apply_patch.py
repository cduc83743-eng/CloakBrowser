#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
yagi_apply_patch.py
====================
YagiChrome C++ Source Patcher — Cross-platform, CRLF-safe

Thay vì dùng `git apply` (hay bị lỗi CRLF trên Windows runner),
script này patch TRỰC TIẾP vào file C++ bằng cách tìm kiếm và
chèn/thay thế chuỗi văn bản — hoàn toàn không phụ thuộc vào
line endings hay git index.

Tính năng được patch:
  LocationIconView — Omnibox Profile Badge
    - Đọc "profile.name" từ PrefService của Profile hiện tại
    - Hiển thị tên đó dưới dạng capsule label trên Omnibox
    - Hoạt động trên MỌI trang web (HTTP + HTTPS)
    - Fallback hoàn toàn an toàn khi profile.name rỗng

Cách dùng:
    python yagi_apply_patch.py --src C:\\chromium\\src
    python yagi_apply_patch.py --src /path/to/chromium/src --verify

Exit codes:
    0 = Tất cả patch áp dụng thành công
    1 = Một hoặc nhiều patch thất bại
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("yagi_patch")


# ═════════════════════════════════════════════════════════════════════════════
# PHẦN 1: NỘI DUNG PATCH — Định nghĩa CHÍNH XÁC những gì cần thêm/thay
# ═════════════════════════════════════════════════════════════════════════════

# ─── location_icon_view.h ────────────────────────────────────────────────────
# Thêm khai báo GetCustomProfileName() vào class LocationIconView
HEADER_FILE = "chrome/browser/ui/views/location_bar/location_icon_view.h"

# Tìm dòng khai báo GetText() hoặc ShouldShowLabel() để chèn SAU đó
HEADER_SEARCH = "  bool ShouldShowLabel() const override;"
HEADER_INSERT_AFTER = """  bool ShouldShowLabel() const override;

  // YagiChrome: Returns profile.name from Preferences, empty if not set.
  std::u16string GetCustomProfileName() const;"""


# ─── location_icon_view.cc ───────────────────────────────────────────────────
CC_FILE = "chrome/browser/ui/views/location_bar/location_icon_view.cc"

# 1a. Thêm #include cần thiết — chèn SAU dòng #include <utility>
CC_INCLUDE_SEARCH = '#include <utility>'
CC_INCLUDE_INSERT_AFTER = '''#include <utility>

#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/profiles/profile.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/web_contents.h"'''

# 1b. Thay thế hàm ShouldShowLabel() hiện tại
CC_SHOULDSHOW_SEARCH = """\
bool LocationIconView::ShouldShowLabel() const {
  return IconLabelBubbleView::ShouldShowLabel();
}"""

CC_SHOULDSHOW_REPLACE = """\
// ═══════════════════════════════════════════════════════════════
// YagiChrome — Omnibox Profile Badge
// Đọc profile.name từ PrefService của Profile hiện hành và
// hiển thị nó như một capsule label cạnh biểu tượng bảo mật.
// Python launcher (browser.py) ghi profile.name vào Preferences
// trước khi khởi động trình duyệt.
// ═══════════════════════════════════════════════════════════════
std::u16string LocationIconView::GetCustomProfileName() const {
  if (!delegate_)
    return std::u16string();

  content::WebContents* wc = delegate_->GetWebContents();
  if (!wc)
    return std::u16string();

  Profile* profile = Profile::FromBrowserContext(wc->GetBrowserContext());
  if (!profile)
    return std::u16string();

  const std::string name = profile->GetPrefs()->GetString("profile.name");
  if (name.empty())
    return std::u16string();

  return base::UTF8ToUTF16(name);
}

bool LocationIconView::ShouldShowLabel() const {
  // YagiChrome: hiển thị label khi có tên profile, fallback về mặc định.
  if (!GetCustomProfileName().empty())
    return true;
  return IconLabelBubbleView::ShouldShowLabel();
}"""

# 1c. Thay thế hàm GetText() hiện tại
CC_GETTEXT_SEARCH = """\
std::u16string LocationIconView::GetText() const {
  return IconLabelBubbleView::GetText();
}"""

CC_GETTEXT_REPLACE = """\
std::u16string LocationIconView::GetText() const {
  // YagiChrome: hiển thị tên profile thay vì text bảo mật mặc định.
  const std::u16string name = GetCustomProfileName();
  if (!name.empty())
    return name;
  return IconLabelBubbleView::GetText();
}"""


# ═════════════════════════════════════════════════════════════════════════════
# PHẦN 2: ENGINE PATCH — Đọc/ghi file, tìm kiếm chuỗi, chèn/thay thế
# ═════════════════════════════════════════════════════════════════════════════

def read_file(path: Path) -> str:
    """Đọc file, normalize line endings về LF để xử lý nhất quán."""
    raw = path.read_bytes()
    # Normalize CRLF → LF để tránh mọi vấn đề so sánh chuỗi
    return raw.replace(b"\r\n", b"\n").decode("utf-8")


def write_file(path: Path, content: str) -> None:
    """Ghi file với LF line endings (chuẩn cho Chromium source)."""
    path.write_bytes(content.encode("utf-8"))


def already_patched(content: str, marker: str) -> bool:
    """Kiểm tra xem patch đã được áp dụng trước đó chưa."""
    return marker in content


def patch_insert_after(content: str, search: str, insert: str, label: str) -> tuple[str, bool]:
    """
    Tìm `search` trong `content` và thay thế bằng `insert`.
    Trả về (content_mới, success).
    """
    if search not in content:
        log.error("  [%s] Không tìm thấy anchor:\n    %r", label, search[:80])
        return content, False

    new_content = content.replace(search, insert, 1)
    log.info("  [%s] ✓ Áp dụng thành công", label)
    return new_content, True


def patch_replace(content: str, search: str, replace: str, label: str) -> tuple[str, bool]:
    """
    Tìm `search` trong `content` và thay thế bằng `replace`.
    Trả về (content_mới, success).
    """
    if search not in content:
        log.error("  [%s] Không tìm thấy đoạn cần thay thế:\n    %r", label, search[:80])
        return content, False

    new_content = content.replace(search, replace, 1)
    log.info("  [%s] ✓ Áp dụng thành công", label)
    return new_content, True


# ═════════════════════════════════════════════════════════════════════════════
# PHẦN 3: CÁC HÀM PATCH CHO TỪNG FILE
# ═════════════════════════════════════════════════════════════════════════════

def patch_header(src_root: Path) -> bool:
    """Patch location_icon_view.h — thêm khai báo GetCustomProfileName()."""
    path = src_root / HEADER_FILE
    log.info("Patching: %s", HEADER_FILE)

    if not path.exists():
        log.error("  File không tồn tại: %s", path)
        return False

    content = read_file(path)

    # Kiểm tra đã patch chưa
    if "GetCustomProfileName" in content:
        log.info("  Đã được patch trước đó — bỏ qua.")
        return True

    content, ok = patch_insert_after(
        content,
        HEADER_SEARCH,
        HEADER_INSERT_AFTER,
        label="header:GetCustomProfileName decl",
    )
    if not ok:
        return False

    write_file(path, content)
    return True


def patch_cc(src_root: Path) -> bool:
    """Patch location_icon_view.cc — thêm includes + implement GetCustomProfileName()
    + override ShouldShowLabel() + override GetText()."""
    path = src_root / CC_FILE
    log.info("Patching: %s", CC_FILE)

    if not path.exists():
        log.error("  File không tồn tại: %s", path)
        return False

    content = read_file(path)
    all_ok = True

    # ── 1. Thêm #include ──────────────────────────────────────────────────
    if "chrome/browser/profiles/profile.h" in content:
        log.info("  [cc:includes] Đã có — bỏ qua.")
    else:
        content, ok = patch_insert_after(
            content,
            CC_INCLUDE_SEARCH,
            CC_INCLUDE_INSERT_AFTER,
            label="cc:includes",
        )
        all_ok = all_ok and ok

    # ── 2. Thay thế ShouldShowLabel() + thêm GetCustomProfileName() ───────
    if "GetCustomProfileName" in content:
        log.info("  [cc:GetCustomProfileName] Đã có — bỏ qua.")
    else:
        content, ok = patch_replace(
            content,
            CC_SHOULDSHOW_SEARCH,
            CC_SHOULDSHOW_REPLACE,
            label="cc:ShouldShowLabel+GetCustomProfileName",
        )
        all_ok = all_ok and ok

    # ── 3. Thay thế GetText() ─────────────────────────────────────────────
    if "YagiChrome: hiển thị tên profile" in content:
        log.info("  [cc:GetText] Đã có — bỏ qua.")
    else:
        content, ok = patch_replace(
            content,
            CC_GETTEXT_SEARCH,
            CC_GETTEXT_REPLACE,
            label="cc:GetText",
        )
        all_ok = all_ok and ok

    if all_ok:
        write_file(path, content)
    return all_ok


# ═════════════════════════════════════════════════════════════════════════════
# PHẦN 4: VERIFY — Kiểm tra patch đã áp dụng đúng chưa
# ═════════════════════════════════════════════════════════════════════════════

def verify(src_root: Path) -> bool:
    """Kiểm tra các marker quan trọng có mặt trong source sau khi patch."""
    log.info("Verifying patches...")
    checks = [
        (HEADER_FILE, "GetCustomProfileName",          "Header has decl"),
        (CC_FILE,     "chrome/browser/profiles/profile.h", "CC has profile.h include"),
        (CC_FILE,     "content/public/browser/web_contents.h", "CC has web_contents.h include"),
        (CC_FILE,     "GetCustomProfileName",          "CC has implementation"),
        (CC_FILE,     "Profile::FromBrowserContext",   "CC uses correct API"),
        (CC_FILE,     "base::UTF8ToUTF16",             "CC has UTF conversion"),
        (CC_FILE,     "YagiChrome",                    "CC has YagiChrome marker"),
    ]

    all_ok = True
    for rel_path, marker, description in checks:
        path = src_root / rel_path
        if not path.exists():
            log.error("  ✗ File missing: %s", rel_path)
            all_ok = False
            continue
        content = read_file(path)
        if marker in content:
            log.info("  ✓ %s", description)
        else:
            log.error("  ✗ MISSING: %s  (marker: %r)", description, marker)
            all_ok = False

    return all_ok


# ═════════════════════════════════════════════════════════════════════════════
# PHẦN 5: MAIN
# ═════════════════════════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(
        description="YagiChrome C++ Source Patcher — CRLF-safe, idempotent"
    )
    parser.add_argument(
        "--src",
        required=True,
        help="Đường dẫn thư mục gốc Chromium source (chứa thư mục chrome/)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Chỉ kiểm tra patch đã áp dụng chưa, không ghi file",
    )
    args = parser.parse_args()

    src_root = Path(args.src).resolve()
    log.info("Chromium source root: %s", src_root)

    # Kiểm tra src_root hợp lệ
    if not (src_root / "chrome").exists():
        log.error("Không tìm thấy thư mục 'chrome/' trong: %s", src_root)
        log.error("Hãy chắc chắn --src trỏ đúng vào thư mục gốc Chromium source.")
        return 1

    if args.verify:
        return 0 if verify(src_root) else 1

    # ── Áp dụng patches ───────────────────────────────────────────────────
    log.info("=" * 60)
    log.info("  YagiChrome Omnibox Badge — Applying C++ Patches")
    log.info("=" * 60)

    results = [
        patch_header(src_root),
        patch_cc(src_root),
    ]

    log.info("=" * 60)
    if all(results):
        log.info("  ✅ TẤT CẢ PATCH ÁP DỤNG THÀNH CÔNG")
        log.info("=" * 60)
        # Tự động verify sau khi patch
        return 0 if verify(src_root) else 1
    else:
        log.error("  ❌ MỘT HOẶC NHIỀU PATCH THẤT BẠI — xem log bên trên")
        log.info("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
