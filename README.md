# eink-weather

A weather forecast on an old Sony PRS-T1 e-reader, for Lamberhurst, Kent, or any place set in `config.toml`.

![The forecast on a Sony PRS-T1, in landscape](docs/reader.jpg)

The weather data is read with **GribReader** from Hugo Pendlebury's
[gribtoarrow](https://github.com/hugopendlebury/gribtoarrow), which turns GRIB files into Apache Arrow tables. It
downloads only the messages needed, using the `.index` files ECMWF publishes, and picks out the grid point nearest the
location.

```
GitHub Actions (every 6 h, free)                         Sony PRS-T1 (Android 2.2, rooted)
  fetch.py   ECMWF open data --gribtoarrow--> weather.json    eink-weather.apk
  render.py  -> 600x800 16-grey weather.png  --gh-pages-->    wakes every 3 h, Wi-Fi on, SNTP time,
                                                              HTTPS GET with its own TLS 1.3 stack,
                                                              full-screen image, Wi-Fi off
```

## Settings: `config.toml`

```toml
[location]
name = "Lamberhurst"   # shown in the header
lat = 51.100           # degrees north (negative for south)
lon = 0.391            # degrees east (negative for west)

[[birthday]]           # one block per person; date is "dd-mm"
date = "02-02"
name = "Karen"
# style = "hearts"     # hearts instead of confetti
```

Edit it and push (or edit it on GitHub): the workflow runs straight away and publishes the new images. On a birthday, the header
shows "Happy Birthday Karen!" with party poppers; if several people share a day, the names are joined ("Karen & Holly").
Christmas Day and New Year's Day have their own headers. A wrong date format stops the run with a message saying which
entry is wrong.

## Server side

- `fetch.py` downloads, for each forecast step of the newest complete ECMWF IFS 0.25° run, only the GRIB messages it needs:
  2t, 10u/10v, 10fg, tp, tcc and msl. It uses `GribReader.from_url(..., where={"param": [...]})` and the ECMWF `.index` files,
  about 3 MB per step instead of about 120 MB. It takes the grid point nearest the location in `config.toml` with
  `with_locations`, and writes `weather.json`: °C, m/s, mm per interval, cloud %, hPa.
- **Chance of rain** comes from the ECMWF ensemble (ENS, 50 runs at 0.25°): only `tp` for every run, every 6 h out to 144 h,
  about 18 MB per step and about 450 MB per update. Each 6 h block gets the share of runs with at least 0.2 mm, and
  each (UTC) day gets the share with at least 1 mm plus the runs' median and 90th-percentile amounts. `--no-ensemble`
  skips it. It took about 5 min on a slow home link; a GitHub runner is much faster.
- 06z/18z runs stop at 90 h, so the days after that come from the 00z/12z run six hours earlier (only its later steps,
  about 40 MB).
- `render.py` draws `weather.png`: 600×800 portrait (the T1's native orientation), quantised to the panel's 16 greys, with
  current conditions, a 48 h temperature line, and under it on the same time axis a rain panel. The panel has grey columns for
  the chance of rain on a fixed 0–100 % scale and black bars for the forecast amount in mm per 3 h, plus the 48 h total. The daily
  table has a chance-of-rain gauge and the ensemble's median amount. Days only the ensemble reaches show rain only.
- The bottom-right corner (`BATTERY_BOX`, 88×26 px) is left blank. The reader app draws its battery level there.
- `render.py --orientation landscape` draws the same content as 800×600 for a reader turned on its side. The workflow
  publishes both `weather.png` and `weather-landscape.png`.
- `occasions.py` swaps the header for a festive banner on special days: party poppers and confetti, with the person's
  name, on the birthdays in `config.toml`; Santa's sleigh with reindeer on Christmas Day; and Big Ben at midnight with
  fireworks and a popping champagne bottle on New Year's Day. Preview one with `render.py --date 2027-09-28`.
- `.github/workflows/forecast.yml` runs both four times a day and force-pushes `site/` as a single commit to `gh-pages`.

Local run:

```sh
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt truststore
.venv/bin/python fetch.py --out site/weather.json && .venv/bin/python render.py
```

`truststore` is optional. It makes Python use the macOS keychain if its own CA bundle is missing.

## Reader side (`android/`)

`./build.sh` builds `build/eink-weather.apk` without Gradle or an Android SDK install. It downloads pinned, SHA-256-checked
tools into `.tools/`: the API 8 android.jar, R8, aapt2, apksig and BouncyCastle 1.87. It then:

1. compiles against the Android 2.2 android.jar;
2. uses R8 to shrink BouncyCastle (to about 4,200 methods) and move it into `eink.weather.z`, so it can't clash with the old
   `org.bouncycastle` built into Android 2.2;
3. checks, with `tools/check_api.py`, that every platform method the shrunk code calls exists in API 8;
4. runs the shrunk TLS code on the desktop JVM against GitHub Pages, including rejection tests for an untrusted root and an
   expired certificate (`SKIP_NET_TEST=1` skips this);
5. signs the APK with v1 signing and SHA-1 digests, which is what Android 2.2 verifies.

Why its own TLS: Android 2.2 only supports TLS 1.0, and GitHub Pages needs TLS 1.2 or later. The app uses BouncyCastle's
low-level TLS client (TLS 1.3/1.2, SNI) over a plain socket. It trusts only the bundled ISRG/Let's Encrypt roots in
`assets/roots/`, and checks certificate dates against SNTP time, because the reader's clock resets when its battery runs flat.

The app's behaviour:
- It shows the last image full screen. Tap the screen to refresh.
- An `AlarmManager` RTC_WAKEUP alarm refreshes it every `interval_minutes`. If a refresh fails, it retries after 30 minutes.
- If the app switched Wi-Fi on, it switches it off again afterwards.
- It does a black flash before drawing, to clear e-ink ghosting.
- It keeps the screen on only while on USB power. Set `keep_awake=always` for a permanently powered display.
- It draws the reader's battery level (with a bolt while charging) in the image's bottom-right corner, redrawn in 5 % steps.
- **Press and hold** the screen to turn the forecast: portrait → landscape → landscape the other way. The reader has no
  orientation sensor, so it can't notice by itself. The choice is remembered, and the matching image is downloaded.
- `orientation=landscape` in `eink_weather.txt` makes it fetch `weather-landscape.png` and turn it 90° to fill the portrait
  panel. Use `rotate=270` if you turn the reader the other way. The app rotates the image itself, so it doesn't depend on
  the Sony firmware rotating the screen.
- Settings come from `eink_weather.txt` in the root of the READER volume (see `android/eink_weather.txt`).
- It logs to logcat and to `eink_weather.log` on the READER volume.

Installing it needs adb, which the stock firmware has switched off. On firmware 1.0.04 the MobileRead `enable-adb` package
(porkupan's flash_packages) switches it on by changing only the boot ramdisk; `disable-adb` puts the stock one back.
Copy its files to the root of the READER volume, then start the reader holding Home + Menu. Root isn't needed:
`adb install` works as is. After every replug, switch USB debugging off and on again on the reader before adb sees it.
Then run `android/install.sh`.

## Verified on the device (PRS-T1, firmware 1.0.04.12210)

- The app starts, draws full screen and works as the home screen.
- Wi-Fi on → SNTP → TLS 1.3 (ChaCha20-Poly1305) to GitHub Pages → 23 KB image → Wi-Fi off takes about 22 s. The first
  TLS handshake takes 2.8 s on the i.MX508; with the app already loaded, 0.3 s.

## Not yet verified

- What the T1 shows when it goes to sleep. Sony's sleep screen may cover the forecast when on battery, which is why
  `keep_awake=charging` is the default.
- Whether the black flash triggers a full e-ink refresh with Sony's EPD driver.
