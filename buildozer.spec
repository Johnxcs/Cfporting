[app]
title = Cyberface Porter
package.name = cyberfaceporter
package.domain = org.portertools
source.dir = .
source.include_exts = py,kv,png,jpg,txt,json
source.exclude_dirs = bin,.buildozer,.github,__pycache__
source.exclude_patterns = build.log
version = 0.1.0
requirements = python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 0

# Let buildozer manage its own SDK/NDK (avoids unexpanded $ANDROID_HOME and
# the interactive license prompt that hangs/fails CI builds).
android.api = 34
android.minapi = 23
android.ndk = 25b
android.accept_sdk_license = True
# One arch only: p4a recreates its pip venv for each arch and a new pip release breaks that second pass.
android.archs = arm64-v8a
# Files are opened with the system document picker, so no storage permission is needed.
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
