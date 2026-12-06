package eink.weather;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.BatteryManager;

/**
 * The reader's battery level, drawn into the blank bottom-right corner that render.py leaves in the forecast image
 * (BATTERY_BOX there): only the reader knows its own battery.
 */
final class BatteryBadge {
    /** Keep in step with BATTERY_BOX in render.py. */
    static final int BATTERY_W = 88;
    static final int BATTERY_H = 26;

    final int percent;
    final boolean charging;

    private BatteryBadge(int percent, boolean charging) {
        this.percent = percent;
        this.charging = charging;
    }

    /** Current state from the sticky battery broadcast, or null if there is none. */
    static BatteryBadge read(Context context) {
        Intent battery = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        return battery == null ? null : from(battery);
    }

    static BatteryBadge from(Intent battery) {
        int level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
        if (level < 0 || scale <= 0) {
            return null;
        }
        boolean plugged = battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
        return new BatteryBadge(Math.min(100, level * 100 / scale), plugged);
    }

    /** Whether the drawn badge would look different: 5 % steps, so the e-ink isn't redrawn for every 1 %. */
    boolean differsFrom(BatteryBadge other) {
        return other == null || charging != other.charging || percent / 5 != other.percent / 5;
    }

    /** A copy of {@code forecast} with the badge drawn in its bottom-right corner. */
    Bitmap drawOn(Bitmap forecast) {
        Bitmap out = forecast.copy(Bitmap.Config.ARGB_8888, true);
        if (out == null) {
            return forecast;
        }
        Canvas c = new Canvas(out);
        float right = out.getWidth() - 6;
        float bottom = out.getHeight() - 5;

        Paint white = new Paint();
        white.setColor(Color.WHITE);
        c.drawRect(out.getWidth() - BATTERY_W, out.getHeight() - BATTERY_H, out.getWidth(), out.getHeight(), white);

        // battery body 30x15 with a nub on the right, filled in proportion to the charge
        RectF body = new RectF(right - 33, bottom - 15, right - 3, bottom);
        Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        line.setColor(Color.BLACK);
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeWidth(2);
        c.drawRect(body, line);
        Paint fill = new Paint();
        fill.setColor(percent <= 15 ? Color.BLACK : Color.rgb(85, 85, 85));
        float inner = (body.width() - 4) * percent / 100f;
        c.drawRect(body.left + 2, body.top + 2, body.left + 2 + inner, body.bottom - 2, fill);
        Paint solid = new Paint();
        solid.setColor(Color.BLACK);
        c.drawRect(right - 3, bottom - 10, right, bottom - 5, solid);

        if (charging) {
            // a lightning bolt over the body, white-edged so it shows on the fill
            Path bolt = new Path();
            float cx = body.centerX();
            float cy = body.centerY();
            bolt.moveTo(cx + 2, cy - 8);
            bolt.lineTo(cx - 5, cy + 1);
            bolt.lineTo(cx - 0.5f, cy + 1);
            bolt.lineTo(cx - 2, cy + 8);
            bolt.lineTo(cx + 5, cy - 1);
            bolt.lineTo(cx + 0.5f, cy - 1);
            bolt.close();
            Paint edge = new Paint(Paint.ANTI_ALIAS_FLAG);
            edge.setColor(Color.WHITE);
            edge.setStyle(Paint.Style.STROKE);
            edge.setStrokeWidth(3);
            c.drawPath(bolt, edge);
            Paint boltFill = new Paint(Paint.ANTI_ALIAS_FLAG);
            boltFill.setColor(Color.BLACK);
            c.drawPath(bolt, boltFill);
        }

        Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
        text.setColor(Color.BLACK);
        text.setTextSize(17);
        text.setTypeface(Typeface.DEFAULT_BOLD);
        text.setTextAlign(Paint.Align.RIGHT);
        c.drawText(percent + "%", body.left - 4, bottom - 1, text);
        return out;
    }
}
