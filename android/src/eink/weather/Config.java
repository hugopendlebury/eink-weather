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
 * url=https://hugopendlebury.github.io/eink-weather/weather.png
 * interval_minutes=180
 * ntp=pool.ntp.org
 * keep_awake=charging      # charging | always | never
 * wifi_off_after=true      # switch Wi-Fi off again after the download if the app switched it on
 * flash=true               # black flash before drawing, to clear e-ink ghosting
 * </pre>
 */
final class Config {
    static final String FILE_NAME = "eink_weather.txt";

    String url = "https://hugopendlebury.github.io/eink-weather/weather.png";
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
            return c;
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
        return c;
    }
}
