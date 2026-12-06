package eink.weather;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Matrix;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Handler;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.TextView;

/**
 * Shows the latest forecast image full screen and refreshes it on a schedule. Tap the screen to refresh now; press and
 * hold to turn the forecast (portrait, landscape, landscape the other way): the reader has no sensor to notice by itself.
 * The battery level is drawn into the image's bottom-right corner.
 */
public class WeatherActivity extends Activity {

    private final Handler handler = new Handler();
    private final Log log = new Log();
    private ImageView image;
    private TextView status;
    private Config config;
    private volatile boolean refreshing;
    /** Settings changed (a turn) while a refresh was already downloading the old image: fetch again when it ends. */
    private boolean refreshAgain;
    /** The forecast as downloaded, before the battery badge and rotation. */
    private Bitmap forecast;
    private BatteryBadge shownBattery;

    private final BroadcastReceiver batteryChanged = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            BatteryBadge now = BatteryBadge.from(intent);
            if (forecast != null && now != null && now.differsFrom(shownBattery)) {
                display();
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.WHITE);
        image = new ImageView(this);
        image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        image.setBackgroundColor(Color.WHITE);
        root.addView(image, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.FILL_PARENT,
                FrameLayout.LayoutParams.FILL_PARENT));
        status = new TextView(this);
        status.setTextColor(Color.BLACK);
        status.setBackgroundColor(Color.WHITE);
        status.setTextSize(14);
        status.setPadding(8, 4, 8, 4);
        root.addView(status, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.RIGHT));
        setContentView(root);
        root.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                refresh("tap");
            }
        });
        root.setOnLongClickListener(new View.OnLongClickListener() {
            public boolean onLongClick(View v) {
                turn();
                return true;
            }
        });

        config = loadConfig();
        forecast = Updater.loadSaved(this);
        if (forecast != null) {
            display();
            status.setVisibility(View.GONE);
        } else {
            status.setText("Waiting for the first forecast...");
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        config = loadConfig();
        applyKeepAwake();
        registerReceiver(batteryChanged, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (forecast != null) {
            display();
        }
        if (AlarmReceiver.ACTION_REFRESH.equals(getIntent().getAction())
                || Updater.savedAge(this) > config.intervalMinutes * 60000L) {
            getIntent().setAction(null);
            refresh("resume");
        } else {
            AlarmReceiver.schedule(this, config.intervalMinutes);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        unregisterReceiver(batteryChanged);
    }

    private SharedPreferences prefs() {
        return getSharedPreferences("eink_weather", MODE_PRIVATE);
    }

    private Config loadConfig() {
        return Config.load(log, prefs().getString("orientation", null));
    }

    /** Long press: the next orientation, remembered, and the matching image downloaded. */
    private void turn() {
        String current = config.choice();
        String next = Config.CHOICES[0];
        for (int i = 0; i < Config.CHOICES.length; i++) {
            if (Config.CHOICES[i].equals(current)) {
                next = Config.CHOICES[(i + 1) % Config.CHOICES.length];
            }
        }
        prefs().edit().putString("orientation", next).commit();
        config = loadConfig();
        log.log("orientation now " + next);
        if (forecast != null) {
            display();
        }
        status.setText("Turning to " + next.replace('-', ' ') + "...");
        status.setVisibility(View.VISIBLE);
        refresh("turn");
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
    }

    /** E-ink costs no power to hold an image, but a lit "screen on" stops the CPU sleeping: only when it's on mains. */
    private void applyKeepAwake() {
        boolean keep;
        if ("always".equals(config.keepAwake)) {
            keep = true;
        } else if ("never".equals(config.keepAwake)) {
            keep = false;
        } else {
            Intent battery = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            keep = battery != null && battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
        }
        if (keep) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
    }

    private void refresh(String why) {
        if (refreshing) {
            if ("turn".equals(why)) {
                refreshAgain = true;
            }
            return;
        }
        refreshing = true;
        log.log("refresh (" + why + ")");
        final Config c = config;
        new Thread(new Runnable() {
            public void run() {
                new Updater(WeatherActivity.this, c, log).run(new Updater.Done() {
                    public void done(final Bitmap bitmap, final String error) {
                        handler.post(new Runnable() {
                            public void run() {
                                show(bitmap, error);
                            }
                        });
                    }
                });
            }
        }, "refresh").start();
    }

    private void show(final Bitmap bitmap, String error) {
        refreshing = false;
        if (refreshAgain) {
            refreshAgain = false;
            if (bitmap != null) {
                forecast = bitmap;
            }
            refresh("turn");
            return;
        }
        AlarmReceiver.schedule(this, error == null ? config.intervalMinutes : Math.min(30, config.intervalMinutes));
        if (bitmap == null) {
            String when = new SimpleDateFormat("HH:mm", Locale.UK).format(new Date());
            status.setText("Update failed " + when + ": " + error);
            status.setVisibility(View.VISIBLE);
            AlarmReceiver.release();
            return;
        }
        status.setVisibility(View.GONE);
        forecast = bitmap;
        if (config.flash) {
            // a full black frame makes the e-ink controller do a full (flashing) update, clearing ghosting
            image.setImageBitmap(null);
            image.setBackgroundColor(Color.BLACK);
            handler.postDelayed(new Runnable() {
                public void run() {
                    image.setBackgroundColor(Color.WHITE);
                    display();
                    releaseLater();
                }
            }, 400);
        } else {
            display();
            releaseLater();
        }
    }

    /** Draws the current forecast with the battery level, turned as configured. */
    private void display() {
        BatteryBadge battery = BatteryBadge.read(this);
        Bitmap withBadge = battery == null ? forecast : battery.drawOn(forecast);
        shownBattery = battery;
        image.setImageBitmap(oriented(withBadge));
    }

    /** Turns the image as configured, so a landscape forecast fills the screen of a reader turned on its side. */
    private Bitmap oriented(Bitmap bitmap) {
        int degrees = config.rotationFor(bitmap.getWidth(), bitmap.getHeight());
        if (degrees == 0) {
            return bitmap;
        }
        Matrix m = new Matrix();
        m.postRotate(degrees);
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), m, true);
    }

    /** Give the e-ink panel time to finish drawing before the reader is allowed to sleep. */
    private void releaseLater() {
        handler.postDelayed(new Runnable() {
            public void run() {
                AlarmReceiver.release();
            }
        }, 3000);
    }
}
