#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
yagi_apply_patch.py
====================
YagiChrome C++ Source Patcher — Chromium 146.0.7680.177
Cross-platform, CRLF-safe, idempotent.

Patch mục tiêu:
  LocationIconView — Omnibox Profile Badge
  - Hiển thị "profile.name" từ Preferences dạng capsule trên Omnibox
  - Hoạt động trên MỌI trang web (http + https + chrome://)
  - Zero-regression: fallback về Chromium gốc khi profile.name rỗng

Dựa trên source code THỰC TẾ của Chromium 146.0.7680.177:
  Delegate interface chỉ có GetWebContents() (KHÔNG có GetProfile())
  → Dùng Profile::FromBrowserContext(wc->GetBrowserContext())

Cách dùng:
    python yagi_apply_patch.py --src C:\\chromium\\src
    python yagi_apply_patch.py --src /chromium/src --verify

Exit codes: 0 = OK, 1 = Lỗi
"""

from __future__ import annotations
import argparse
import logging
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("yagi_patch")


# ═══════════════════════════════════════════════════════════════════════════════
# FILE 1: location_icon_view.h
# ═══════════════════════════════════════════════════════════════════════════════
H_FILE = "chrome/browser/ui/views/location_bar/location_icon_view.h"

# Anchor: dòng raw_ptr<Delegate> — luôn có, duy nhất trong Chromium 146
# (Chromium 146 dùng DanglingUntriaged annotation)
H_ANCHOR = "  raw_ptr<Delegate, DanglingUntriaged> delegate_;"

# Chèn GetCustomProfileName() declaration NGAY TRƯỚC dòng raw_ptr
H_INSERT = """\
  // YagiChrome: trả về profile.name từ Preferences, rỗng nếu chưa set.
  std::u16string GetCustomProfileName() const;

  raw_ptr<Delegate, DanglingUntriaged> delegate_;"""


# ═══════════════════════════════════════════════════════════════════════════════
# FILE 2: location_icon_view.cc
# ═══════════════════════════════════════════════════════════════════════════════
CC_FILE = "chrome/browser/ui/views/location_bar/location_icon_view.cc"

# ── 2a. Thêm #include sau dòng content/public/browser/web_contents.h ──────────
# (dòng này ĐÃ CÓ trong Chromium 146 — chèn thêm 2 dòng sau nó)
CC_INC_ANCHOR = '#include "content/public/browser/web_contents.h"'
CC_INC_INSERT = '''\
#include "content/public/browser/web_contents.h"
#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/profiles/profile.h"
#include "components/prefs/pref_service.h"'''

# ── 2b. Override GetText() ─────────────────────────────────────────────────────
# Source gốc Chromium 146 (copy chính xác từ source thực tế):
CC_GETTEXT_ORIGINAL = """\
std::u16string LocationIconView::GetText() const {
  if (delegate_->IsEditingOrEmpty()) {
    return std::u16string();
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(
          content::kChromeUIScheme) ||
      (contextual_tasks::ShouldShowExpandedSecurityChip() &&
       delegate_->GetLocationBarModel()->IsContextualTasksPage())) {
    return l10n_util::GetStringUTF16(IDS_SHORT_PRODUCT_NAME);
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(url::kFileScheme)) {
    return l10n_util::GetStringUTF16(IDS_OMNIBOX_FILE);
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(
          dom_distiller::kDomDistillerScheme)) {
    return l10n_util::GetStringUTF16(IDS_OMNIBOX_READER_MODE);
  }

  if (delegate_->GetWebContents()) {
    // On ChromeOS, this can be called using web_contents from
    // SimpleWebViewDialog::GetWebContents() which always returns null.
    // TODO(crbug.com/40501128) Remove the null check and make
    // SimpleWebViewDialog::GetWebContents return the proper web contents
    // instead.
    const std::u16string extension_name =
        extensions::ui_util::GetEnabledExtensionNameForUrl(
            delegate_->GetLocationBarModel()->GetURL(),
            delegate_->GetWebContents()->GetBrowserContext());
    if (!extension_name.empty()) {
      return extension_name;
    }
  }

  return delegate_->GetLocationBarModel()->GetSecureDisplayText();
}"""

CC_GETTEXT_PATCHED = """\
std::u16string LocationIconView::GetText() const {
  // ── YagiChrome: Profile Badge ──────────────────────────────────────
  // Nếu profile.name đã được set, trả về tên đó thay vì security text.
  // Python launcher ghi profile.name vào Preferences trước khi launch.
  {
    const std::u16string profile_name = GetCustomProfileName();
    if (!profile_name.empty()) {
      return profile_name;
    }
  }
  // ── End YagiChrome ─────────────────────────────────────────────────

  if (delegate_->IsEditingOrEmpty()) {
    return std::u16string();
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(
          content::kChromeUIScheme) ||
      (contextual_tasks::ShouldShowExpandedSecurityChip() &&
       delegate_->GetLocationBarModel()->IsContextualTasksPage())) {
    return l10n_util::GetStringUTF16(IDS_SHORT_PRODUCT_NAME);
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(url::kFileScheme)) {
    return l10n_util::GetStringUTF16(IDS_OMNIBOX_FILE);
  }

  if (delegate_->GetLocationBarModel()->GetURL().SchemeIs(
          dom_distiller::kDomDistillerScheme)) {
    return l10n_util::GetStringUTF16(IDS_OMNIBOX_READER_MODE);
  }

  if (delegate_->GetWebContents()) {
    // On ChromeOS, this can be called using web_contents from
    // SimpleWebViewDialog::GetWebContents() which always returns null.
    // TODO(crbug.com/40501128) Remove the null check and make
    // SimpleWebViewDialog::GetWebContents return the proper web contents
    // instead.
    const std::u16string extension_name =
        extensions::ui_util::GetEnabledExtensionNameForUrl(
            delegate_->GetLocationBarModel()->GetURL(),
            delegate_->GetWebContents()->GetBrowserContext());
    if (!extension_name.empty()) {
      return extension_name;
    }
  }

  return delegate_->GetLocationBarModel()->GetSecureDisplayText();
}

// ── YagiChrome: GetCustomProfileName() implementation ──────────────────────
// Đọc "profile.name" từ PrefService của Profile hiện hành.
// API path đúng cho Chromium 146 (Delegate không có GetProfile()):
//   GetWebContents() → GetBrowserContext() → Profile::FromBrowserContext()
std::u16string LocationIconView::GetCustomProfileName() const {
  if (!delegate_) {
    return std::u16string();
  }
  content::WebContents* wc = delegate_->GetWebContents();
  if (!wc) {
    return std::u16string();
  }
  Profile* profile = Profile::FromBrowserContext(wc->GetBrowserContext());
  if (!profile) {
    return std::u16string();
  }
  const std::string name = profile->GetPrefs()->GetString("profile.name");
  if (name.empty()) {
    return std::u16string();
  }
  return base::UTF8ToUTF16(name);
}
// ── End YagiChrome ───────────────────────────────────────────────────────────"""

# ── 2c. Override GetShowText() ─────────────────────────────────────────────────
# Chromium 146 dùng GetShowText() để quyết định có vẽ label không,
# KHÔNG phải ShouldShowLabel() trực tiếp.
# Ta override GetShowText() → true khi có profile name.
CC_SHOWTEXT_ORIGINAL = """\
bool LocationIconView::GetShowText() const {
  if (delegate_->IsEditingOrEmpty()) {
    return false;
  }

  const auto* location_bar_model = delegate_->GetLocationBarModel();
  const GURL& url = location_bar_model->GetURL();
  if (url.SchemeIs(content::kChromeUIScheme) ||
      url.SchemeIs(extensions::kExtensionScheme) ||
      url.SchemeIs(url::kFileScheme) ||
      url.SchemeIs(dom_distiller::kDomDistillerScheme) ||
      (location_bar_model->IsContextualTasksPage() &&
       contextual_tasks::ShouldShowExpandedSecurityChip())) {
    return true;
  }

  return !location_bar_model->GetSecureDisplayText().empty();
}"""

CC_SHOWTEXT_PATCHED = """\
bool LocationIconView::GetShowText() const {
  // ── YagiChrome: luôn hiển thị label khi có tên profile ─────────────
  if (!GetCustomProfileName().empty()) {
    return true;
  }
  // ── End YagiChrome ──────────────────────────────────────────────────

  if (delegate_->IsEditingOrEmpty()) {
    return false;
  }

  const auto* location_bar_model = delegate_->GetLocationBarModel();
  const GURL& url = location_bar_model->GetURL();
  if (url.SchemeIs(content::kChromeUIScheme) ||
      url.SchemeIs(extensions::kExtensionScheme) ||
      url.SchemeIs(url::kFileScheme) ||
      url.SchemeIs(dom_distiller::kDomDistillerScheme) ||
      (location_bar_model->IsContextualTasksPage() &&
       contextual_tasks::ShouldShowExpandedSecurityChip())) {
    return true;
  }

  return !location_bar_model->GetSecureDisplayText().empty();
}"""


# ═══════════════════════════════════════════════════════════════════════════════
# ENGINE: đọc/ghi/patch file
# ═══════════════════════════════════════════════════════════════════════════════

def read_norm(path: Path) -> str:
    """Đọc file và normalize CRLF → LF."""
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def write_lf(path: Path, content: str) -> None:
    """Ghi file với LF (chuẩn Chromium)."""
    path.write_bytes(content.encode("utf-8"))


def apply_replace(content: str, old: str, new: str, label: str) -> tuple[str, bool]:
    """Tìm `old` và thay bằng `new`. Trả về (content_mới, success)."""
    old_norm = old.replace("\r\n", "\n")
    if old_norm not in content:
        # Thử tìm mờ: bỏ khoảng trắng thừa ở đầu/cuối từng dòng
        log.error("  [%s] ✗ Không tìm thấy anchor. Kiểm tra version Chromium.", label)
        log.debug("  Anchor đầu: %r", old_norm[:120])
        return content, False
    result = content.replace(old_norm, new, 1)
    log.info("  [%s] ✓ OK", label)
    return result, True


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def patch_header(src: Path) -> bool:
    path = src / H_FILE
    log.info("Patching header: %s", H_FILE)
    if not path.exists():
        log.error("  File không tồn tại: %s", path)
        return False

    content = read_norm(path)

    if "GetCustomProfileName" in content:
        log.info("  Đã patch rồi — bỏ qua.")
        return True

    content, ok = apply_replace(content, H_ANCHOR, H_INSERT, "header:decl")
    if not ok:
        return False

    write_lf(path, content)
    return True


def patch_cc(src: Path) -> bool:
    path = src / CC_FILE
    log.info("Patching implementation: %s", CC_FILE)
    if not path.exists():
        log.error("  File không tồn tại: %s", path)
        return False

    content = read_norm(path)
    ok_all = True

    # 1. Thêm #include
    if "chrome/browser/profiles/profile.h" in content:
        log.info("  [cc:includes] Đã có — bỏ qua.")
    else:
        content, ok = apply_replace(content, CC_INC_ANCHOR, CC_INC_INSERT, "cc:includes")
        ok_all = ok_all and ok

    # 2. Override GetText() + thêm GetCustomProfileName() implementation
    if "GetCustomProfileName" in content:
        log.info("  [cc:GetText+impl] Đã có — bỏ qua.")
    else:
        content, ok = apply_replace(
            content, CC_GETTEXT_ORIGINAL, CC_GETTEXT_PATCHED, "cc:GetText+impl"
        )
        ok_all = ok_all and ok

    # 3. Override GetShowText()
    if "YagiChrome: luôn hiển thị label" in content:
        log.info("  [cc:GetShowText] Đã có — bỏ qua.")
    else:
        content, ok = apply_replace(
            content, CC_SHOWTEXT_ORIGINAL, CC_SHOWTEXT_PATCHED, "cc:GetShowText"
        )
        ok_all = ok_all and ok

    if ok_all:
        write_lf(path, content)
    return ok_all


# ═══════════════════════════════════════════════════════════════════════════════
# VERIFY
# ═══════════════════════════════════════════════════════════════════════════════

def verify(src: Path) -> bool:
    log.info("Verifying patches...")
    checks = [
        (H_FILE,  "GetCustomProfileName",           "Header: khai báo GetCustomProfileName()"),
        (CC_FILE, "chrome/browser/profiles/profile.h", "CC: include profile.h"),
        (CC_FILE, "base/strings/utf_string_conversions.h", "CC: include utf_string_conversions.h"),
        (CC_FILE, "Profile::FromBrowserContext",    "CC: dùng đúng API Chromium 146"),
        (CC_FILE, "base::UTF8ToUTF16",              "CC: chuyển đổi UTF-8 → UTF-16"),
        (CC_FILE, "GetCustomProfileName() const",   "CC: implementation đầy đủ"),
        (CC_FILE, "YagiChrome: luôn hiển thị label","CC: GetShowText() override"),
        (CC_FILE, "YagiChrome: Profile Badge",      "CC: GetText() override"),
    ]
    all_ok = True
    for rel, marker, desc in checks:
        p = src / rel
        if not p.exists():
            log.error("  ✗ File không tồn tại: %s", rel)
            all_ok = False
            continue
        if marker in read_norm(p):
            log.info("  ✓ %s", desc)
        else:
            log.error("  ✗ THIẾU: %s", desc)
            all_ok = False
    return all_ok


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> int:
    p = argparse.ArgumentParser(
        description="YagiChrome CRLF-safe C++ Patcher — Chromium 146"
    )
    p.add_argument("--src", required=True,
                   help="Thư mục gốc Chromium source (chứa thư mục chrome/)")
    p.add_argument("--verify", action="store_true",
                   help="Chỉ kiểm tra, không ghi file")
    args = p.parse_args()

    src = Path(args.src).resolve()
    log.info("Chromium source: %s", src)

    if not (src / "chrome").exists():
        log.error("Không tìm thấy chrome/ trong: %s", src)
        return 1

    if args.verify:
        return 0 if verify(src) else 1

    log.info("=" * 60)
    log.info("  YagiChrome — Applying C++ Patches (Chromium 146)")
    log.info("=" * 60)

    ok = all([
        patch_header(src),
        patch_cc(src),
    ])

    log.info("=" * 60)
    if ok:
        log.info("  ✅ PATCH THÀNH CÔNG")
        log.info("=" * 60)
        return 0 if verify(src) else 1
    else:
        log.error("  ❌ PATCH THẤT BẠI — xem log bên trên")
        log.info("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
