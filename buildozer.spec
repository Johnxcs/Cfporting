[app]
title = Cyberface Porter
package.name = cyberfaceporter
package.domain = org.portertools
source.dir = .
source.include_exts = py,kv,png,jpg,txt
version = 0.1.0
requirements = python3,kivy
orientation = portrait
fullscreen = 0
android.api = 35
android.sdk_path = $ANDROID_HOME
android.ndk = 25b
android.minapi = 23
android.archs = arm64-v8a, armeabi-v7a
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
