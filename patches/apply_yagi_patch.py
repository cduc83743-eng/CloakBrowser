import os
import sys

def patch_file(filepath, target, replacement):
    if not os.path.exists(filepath):
        print(f"Error: {filepath} does not exist!")
        sys.exit(1)
        
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    if target in content:
        content = content.replace(target, replacement)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Successfully patched {filepath}")
    else:
        print(f"Error: Target string not found in {filepath}!")
        print("Target string was:")
        print(target)
        sys.exit(1)

# 1. Patch LocationIconView.h
header_path = "chrome/browser/ui/views/location_bar/location_icon_view.h"
h_target = "  std::u16string GetText() const override;\n  bool ShouldShowLabel() const override;"
h_replacement = "  std::u16string GetText() const override;\n  bool ShouldShowLabel() const override;\n  std::u16string GetCustomProfileName() const;"

patch_file(header_path, h_target, h_replacement)

# 2. Patch LocationIconView.cc
cc_path = "chrome/browser/ui/views/location_bar/location_icon_view.cc"

# Add includes
inc_target = '#include "chrome/browser/ui/views/location_bar/location_icon_view.h"'
inc_replacement = '#include "chrome/browser/ui/views/location_bar/location_icon_view.h"\n#include "chrome/browser/profiles/profile.h"\n#include "components/prefs/pref_service.h"'
patch_file(cc_path, inc_target, inc_replacement)

# Inject check at top of ShouldShowLabel
ssl_target = "bool LocationIconView::ShouldShowLabel() const {"
ssl_replacement = "bool LocationIconView::ShouldShowLabel() const {\n  if (!GetCustomProfileName().empty()) {\n    return true;\n  }"
patch_file(cc_path, ssl_target, ssl_replacement)

# Inject check at top of GetText
gt_target = "std::u16string LocationIconView::GetText() const {"
gt_replacement = "std::u16string LocationIconView::GetText() const {\n  std::u16string custom_name = GetCustomProfileName();\n  if (!custom_name.empty()) {\n    return custom_name;\n  }"
patch_file(cc_path, gt_target, gt_replacement)

# Append Helper method to the end of the file
with open(cc_path, 'r', encoding='utf-8') as f:
    cc_content = f.read()

cc_helper = """
std::u16string LocationIconView::GetCustomProfileName() const {
  Profile* profile = delegate_->GetProfile();
  if (profile) {
    std::string profile_name = profile->GetPrefs()->GetString("profile.name");
    if (!profile_name.empty()) {
      return std::u16string(profile_name.begin(), profile_name.end());
    }
  }
  return std::u16string();
}
"""

if "LocationIconView::GetCustomProfileName" not in cc_content:
    with open(cc_path, 'a', encoding='utf-8') as f:
        f.write(cc_helper)
    print("Appended GetCustomProfileName to location_icon_view.cc successfully.")
