[app]

# FORE TOOLS - Android test build
title = FORE TOOLS
package.name = foretools
package.domain = org.foretools
source.dir = app
source.include_exts = py,png,jpg,jpeg,kv,atlas,ttf,txt
version = 0.1.0
requirements = python3==3.11.9,hostpython3==3.11.9,kivy==2.3.0,arabic-reshaper,python-bidi,plyer,pyjnius
p4a.branch = master
orientation = portrait
fullscreen = 0

# Android build target. arm64-v8a matches the Honor 90 Lite.
android.api = 35
android.minapi = 23
android.ndk = 27c
android.archs = arm64-v8a
android.private_storage = True
android.allow_backup = False
android.accept_sdk_license = True
android.enable_androidx = True

# SAF picker is used for media/folder selection; broad storage permissions
# are intentionally not requested.

[buildozer]
log_level = 2
warn_on_root = 1

# Branded high-resolution Android launcher icon and native startup screen.
icon.filename = %(source.dir)s/assets/fore_icon.png
presplash.filename = %(source.dir)s/assets/fore_presplash.png
