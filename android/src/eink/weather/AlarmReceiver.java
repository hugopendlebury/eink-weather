package eink.weather;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;

/** Wakes the reader (screen included, so the e-ink can be redrawn) and asks the activity to refresh. */
public class AlarmReceiver extends BroadcastReceiver {
    static final String ACTION_REFRESH = "eink.weather.REFRESH";

    private static PowerManager.WakeLock wakeLock;

    @Override
    public void onReceive(Context context, Intent intent) {
        acquire(context);
        Intent start = new Intent(context, WeatherActivity.class);
        start.setAction(ACTION_REFRESH);
        start.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        context.startActivity(start);
    }

    /** Turns the screen on and keeps the CPU awake until {@link #release()} (at most 3 minutes). */
    @SuppressWarnings("deprecation")
    static synchronized void acquire(Context context) {
        if (wakeLock == null) {
            PowerManager pm = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.FULL_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP
                    | PowerManager.ON_AFTER_RELEASE, "EinkWeather");
            wakeLock.setReferenceCounted(false);
        }
        wakeLock.acquire(3 * 60 * 1000L);
    }

    static synchronized void release() {
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
    }

    /** Schedules the next refresh {@code minutes} from now (RTC_WAKEUP: fires even when the reader is asleep). */
    static void schedule(Context context, int minutes) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        Intent intent = new Intent(context, AlarmReceiver.class);
        intent.setAction(ACTION_REFRESH);
        PendingIntent pi = PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT);
        am.cancel(pi);
        am.set(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + minutes * 60000L, pi);
    }
}
