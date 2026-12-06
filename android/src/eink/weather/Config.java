package eink.weather;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.io.IOException;

import android.os.Environment;

/**
 * Settings, optionally overridden by {@code eink_weather.txt} in the root of the reader's internal storage (the
 * READER volume when the PRS-T1 is plugged into a computer), one {@code key=value} per line:
 *
 * <pre>
 * orientation=portrait     # portrait (reader upright) | landscape (reader on its side)
 * rotate=auto             # auto | 0 | 90 | 180 | 270: degrees clockwise to turn the image before showing it;
 *                         # auto turns a landscape image 90 (use 270 if you turn the reader the other way)
 * url=https://hugopendlebury.github.io/eink-weather/weather.png   # default depends on orientation
 * interval_minutes=180
 * ntp=pool.ntp.org
 * keep_awake=charging      # charging | always | never
 * wifi_off_after=true      # switch Wi-Fi off again after the download if the app switched it on
 * flash=true               # black flash before drawing, to clear e-ink ghosting
 * </pre>
 */
final class Config {
    static final String FILE_NAME = "eink_weather.txt";

    static final String BASE_URL = "https://hugopendlebury.github.io/eink-weather/";

    String url;
    String orientation = "portrait";
    String rotate = "auto";
    int intervalMinutes = 180;
    String ntp = "pool.ntp.org";
    String keepAwake = "charging";
    boolean wifiOffAfter = true;
    boolean flash = true;

    static File storageRoot() {
        return Environment.getExternalStorageDirectory();
    }

    static Config load(Log log) {
        Config c = new Config();
        File f = new File(storageRoot(), FILE_NAME);
        if (!f.exists()) {
            return c.withDefaults();
        }
        BufferedReader r = null;
        try {
            r = new BufferedReader(new FileReader(f));
            String line;
            while ((line = r.readLine()) != null) {
                int hash = line.indexOf('#');
                if (hash >= 0) {
                    line = line.substring(0, hash);
                }
                int eq = line.indexOf('=');
                if (eq <= 0) {
                    continue;
                }
                String key = line.substring(0, eq).trim();
                String value = line.substring(eq + 1).trim();
                if (key.equals("url")) {
                    c.url = value;
                } else if (key.equals("orientation")) {
                    c.orientation = value;
                } else if (key.equals("rotate")) {
                    c.rotate = value;
                } else if (key.equals("interval_minutes")) {
                    c.intervalMinutes = Math.max(15, Integer.parseInt(value));
                } else if (key.equals("ntp")) {
                    c.ntp = value;
                } else if (key.equals("keep_awake")) {
                    c.keepAwake = value;
                } else if (key.equals("wifi_off_after")) {
                    c.wifiOffAfter = Boolean.valueOf(value).booleanValue();
                } else if (key.equals("flash")) {
                    c.flash = Boolean.valueOf(value).booleanValue();
                }
            }
        } catch (IOException e) {
            log.log("could not read " + f + ": " + e);
        } catch (NumberFormatException e) {
            log.log("bad number in " + f + ": " + e);
        } finally {
            if (r != null) {
                try {
                    r.close();
                } catch (IOException ignored) {
                    // nothing to do
                }
            }
        }
        return c.withDefaults();
    }

    private Config withDefaults() {
        if (url == null || url.length() == 0) {
            url = BASE_URL + ("landscape".equals(orientation) ? "weather-landscape.png" : "weather.png");
        }
        return this;
    }

    /** Degrees clockwise to turn an image of this size before showing it on the portrait screen. */
    int rotationFor(int width, int height) {
        if ("auto".equals(rotate)) {
            return width > height ? 90 : 0;
        }
        try {
            return ((Integer.parseInt(rotate) % 360) + 360) % 360;
        } catch (NumberFormatException e) {
            return 0;
        }
    }
}
