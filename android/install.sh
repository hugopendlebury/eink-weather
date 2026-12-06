#!/usr/bin/env bash
# Installs the app on a rooted PRS-T1 with adb enabled, and copies the sample config to its storage.
set -euo pipefail
cd "$(dirname "$0")"
adb wait-for-device
adb install -r build/eink-weather.apk
adb push eink_weather.txt /sdcard/eink_weather.txt
adb shell am start -n eink.weather/.WeatherActivity
echo "Follow the log with:  adb logcat -s EinkWeather   (also written to eink_weather.log on the READER volume)"
