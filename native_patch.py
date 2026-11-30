#!/usr/bin/env python3
"""Adds Jarvis native features (home-screen widget + near-home geofence alert) to the generated Capacitor Android project."""
import os, sys, re
ROOT = sys.argv[1] if len(sys.argv) > 1 else "android"
PKG = "com.jarvis.assistant"
JAVA = os.path.join(ROOT, "app/src/main/java", *PKG.split("."))
RES = os.path.join(ROOT, "app/src/main/res")
def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)

w(os.path.join(JAVA, "MainActivity.java"), r'''package com.jarvis.assistant;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(JarvisNative.class);
        super.onCreate(savedInstanceState);
    }
}
''')

w(os.path.join(JAVA, "JarvisNative.java"), r'''package com.jarvis.assistant;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "JarvisNative")
public class JarvisNative extends Plugin {

    private boolean has(String perm) {
        return ContextCompat.checkSelfPermission(getContext(), perm) == PackageManager.PERMISSION_GRANTED;
    }

    @PluginMethod
    public void setData(PluginCall call) {
        Context c = getContext();
        c.getSharedPreferences("jarvis", Context.MODE_PRIVATE).edit()
            .putString("data", call.getString("json", "{}")).apply();
        JarvisWidget.refresh(c);
        call.resolve();
    }

    @PluginMethod
    public void setHome(PluginCall call) {
        Double lat = call.getDouble("lat");
        Double lng = call.getDouble("lng");
        Integer radius = call.getInt("radius", 150);
        if (lat == null || lng == null) {
            call.reject("lat/lng required");
            return;
        }
        Context c = getContext();
        c.getSharedPreferences("jarvis", Context.MODE_PRIVATE).edit()
            .putString("lat", String.valueOf(lat))
            .putString("lng", String.valueOf(lng))
            .putInt("radius", radius).apply();
        Geo.register(c);
        call.resolve();
    }

    @PluginMethod
    public void clearHome(PluginCall call) {
        Context c = getContext();
        c.getSharedPreferences("jarvis", Context.MODE_PRIVATE).edit()
            .remove("lat").remove("lng").apply();
        Geo.unregister(c);
        call.resolve();
    }

    @PluginMethod
    public void status(PluginCall call) {
        JSObject o = new JSObject();
        o.put("fine", has(Manifest.permission.ACCESS_FINE_LOCATION));
        o.put("background", Build.VERSION.SDK_INT < 29 || has(Manifest.permission.ACCESS_BACKGROUND_LOCATION));
        call.resolve(o);
    }

    @PluginMethod
    public void requestBackground(PluginCall call) {
        Activity a = getActivity();
        if (!has(Manifest.permission.ACCESS_FINE_LOCATION)) {
            ActivityCompat.requestPermissions(a, new String[]{Manifest.permission.ACCESS_FINE_LOCATION}, 9001);
        } else if (Build.VERSION.SDK_INT >= 29 && !has(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) {
            ActivityCompat.requestPermissions(a, new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, 9002);
        }
        call.resolve();
    }
}
''')

w(os.path.join(JAVA, "Geo.java"), r'''package com.jarvis.assistant;

import android.Manifest;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import androidx.core.content.ContextCompat;
import com.google.android.gms.location.Geofence;
import com.google.android.gms.location.GeofencingRequest;
import com.google.android.gms.location.LocationServices;

class Geo {
    static PendingIntent pi(Context c) {
        Intent i = new Intent(c, GeofenceReceiver.class).setAction("com.jarvis.assistant.GEOFENCE");
        int f = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
        return PendingIntent.getBroadcast(c, 0, i, f);
    }

    static void register(Context c) {
        SharedPreferences p = c.getSharedPreferences("jarvis", Context.MODE_PRIVATE);
        String la = p.getString("lat", null);
        String lo = p.getString("lng", null);
        if (la == null || lo == null) return;
        if (ContextCompat.checkSelfPermission(c, Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) return;
        if (Build.VERSION.SDK_INT >= 29 && ContextCompat.checkSelfPermission(c, Manifest.permission.ACCESS_BACKGROUND_LOCATION) != PackageManager.PERMISSION_GRANTED) return;
        try {
            Geofence g = new Geofence.Builder()
                .setRequestId("home")
                .setCircularRegion(Double.parseDouble(la), Double.parseDouble(lo), (float) p.getInt("radius", 150))
                .setExpirationDuration(Geofence.NEVER_EXPIRE)
                .setTransitionTypes(Geofence.GEOFENCE_TRANSITION_ENTER)
                .build();
            GeofencingRequest r = new GeofencingRequest.Builder().setInitialTrigger(0).addGeofence(g).build();
            LocationServices.getGeofencingClient(c).addGeofences(r, pi(c));
        } catch (Exception e) {
            // permission or play services problem: ignore, retried on next app start
        }
    }

    static void unregister(Context c) {
        try {
            LocationServices.getGeofencingClient(c).removeGeofences(pi(c));
        } catch (Exception e) {
        }
    }
}
''')

w(os.path.join(JAVA, "GeofenceReceiver.java"), r'''package com.jarvis.assistant;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import com.google.android.gms.location.Geofence;
import com.google.android.gms.location.GeofencingEvent;
import org.json.JSONArray;
import org.json.JSONObject;

public class GeofenceReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) {
            Geo.register(c);
            return;
        }
        GeofencingEvent e = GeofencingEvent.fromIntent(i);
        if (e == null || e.hasError() || e.getGeofenceTransition() != Geofence.GEOFENCE_TRANSITION_ENTER) return;

        SharedPreferences p = c.getSharedPreferences("jarvis", Context.MODE_PRIVATE);
        long now = System.currentTimeMillis();
        if (now - p.getLong("lastLoc", 0L) < 4L * 3600L * 1000L) return;

        String names = "";
        try {
            JSONArray a = new JSONObject(p.getString("data", "{}")).optJSONArray("buy");
            if (a != null && a.length() > 0) {
                StringBuilder sb = new StringBuilder();
                for (int k = 0; k < a.length(); k++) {
                    if (k > 0) sb.append(", ");
                    sb.append(a.getString(k));
                }
                names = sb.toString();
            }
        } catch (Exception x) {
        }
        if (names.isEmpty()) return;

        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel("jarvis_loc", "Near home", NotificationManager.IMPORTANCE_HIGH));
        }
        PendingIntent open = PendingIntent.getActivity(c, 1, new Intent(c, MainActivity.class),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, "jarvis_loc") : new Notification.Builder(c);
        b.setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("Almost home - groceries still needed")
            .setContentText(names)
            .setStyle(new Notification.BigTextStyle().bigText(names))
            .setContentIntent(open)
            .setAutoCancel(true);
        nm.notify(4242, b.build());
        p.edit().putLong("lastLoc", now).apply();
    }
}
''')

w(os.path.join(JAVA, "JarvisWidget.java"), r'''package com.jarvis.assistant;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import org.json.JSONArray;
import org.json.JSONObject;

public class JarvisWidget extends AppWidgetProvider {

    static void refresh(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, JarvisWidget.class));
        if (ids.length == 0) return;
        new JarvisWidget().onUpdate(c, m, ids);
    }

    static String join(JSONArray a, int max) {
        if (a == null) return "";
        StringBuilder sb = new StringBuilder();
        for (int k = 0; k < a.length() && k < max; k++) {
            if (k > 0) sb.append("\n");
            sb.append(a.optString(k));
        }
        return sb.toString();
    }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        String tasks = "";
        String buy = "";
        try {
            JSONObject d = new JSONObject(c.getSharedPreferences("jarvis", Context.MODE_PRIVATE).getString("data", "{}"));
            tasks = join(d.optJSONArray("tasks"), 6);
            buy = join(d.optJSONArray("buy"), 6);
        } catch (Exception e) {
        }
        PendingIntent open = PendingIntent.getActivity(c, 2, new Intent(c, MainActivity.class),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_jarvis);
            v.setTextViewText(R.id.w_tasks, tasks.isEmpty() ? "Nothing left today" : tasks);
            v.setTextViewText(R.id.w_buy, buy.isEmpty() ? "Stocked up" : buy);
            v.setOnClickPendingIntent(R.id.w_root, open);
            m.updateAppWidget(id, v);
        }
    }
}
''')

w(os.path.join(RES, "layout/widget_jarvis.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/w_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:padding="12dp"
    android:background="@drawable/widget_bg">
    <TextView android:layout_width="match_parent" android:layout_height="wrap_content"
        android:text="REMINDERS" android:textColor="#22D3EE" android:textSize="11sp" android:textStyle="bold"/>
    <TextView android:id="@+id/w_tasks" android:layout_width="match_parent" android:layout_height="wrap_content"
        android:textColor="#E6F1FF" android:textSize="13sp" android:maxLines="6" android:layout_marginBottom="8dp"/>
    <TextView android:layout_width="match_parent" android:layout_height="wrap_content"
        android:text="TO BUY" android:textColor="#22D3EE" android:textSize="11sp" android:textStyle="bold"/>
    <TextView android:id="@+id/w_buy" android:layout_width="match_parent" android:layout_height="wrap_content"
        android:textColor="#E6F1FF" android:textSize="13sp" android:maxLines="6"/>
</LinearLayout>
''')
w(os.path.join(RES, "drawable/widget_bg.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <solid android:color="#F20D1524"/>
    <corners android:radius="18dp"/>
    <stroke android:width="1dp" android:color="#6622D3EE"/>
</shape>
''')
w(os.path.join(RES, "xml/jarvis_widget_info.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<appwidget-provider xmlns:android="http://schemas.android.com/apk/res/android"
    android:minWidth="250dp"
    android:minHeight="140dp"
    android:updatePeriodMillis="1800000"
    android:initialLayout="@layout/widget_jarvis"
    android:resizeMode="horizontal|vertical"
    android:widgetCategory="home_screen"/>
''')

# --- manifest
mp = os.path.join(ROOT, "app/src/main/AndroidManifest.xml")
m = open(mp, encoding="utf-8").read()
if "JarvisWidget" not in m:
    assert "</application>" in m and "</manifest>" in m, "unexpected manifest"
    m = m.replace("</application>", '''        <receiver android:name=".JarvisWidget" android:exported="false" android:label="Jarvis">
            <intent-filter><action android:name="android.appwidget.action.APPWIDGET_UPDATE"/></intent-filter>
            <meta-data android:name="android.appwidget.provider" android:resource="@xml/jarvis_widget_info"/>
        </receiver>
        <receiver android:name=".GeofenceReceiver" android:exported="false">
            <intent-filter><action android:name="android.intent.action.BOOT_COMPLETED"/></intent-filter>
        </receiver>
    </application>''', 1)
    m = m.replace("</manifest>", '''    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION"/>
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION"/>
    <uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION"/>
    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED"/>
</manifest>''', 1)
    open(mp, "w", encoding="utf-8").write(m)

# --- gradle dependency
gp = os.path.join(ROOT, "app/build.gradle")
g = open(gp, encoding="utf-8").read()
if "play-services-location" not in g:
    assert re.search(r"^dependencies \{", g, re.M), "dependencies block not found"
    g = re.sub(r"^dependencies \{", "dependencies {\n    implementation 'com.google.android.gms:play-services-location:21.3.0'", g, count=1, flags=re.M)
    open(gp, "w", encoding="utf-8").write(g)
print("Jarvis native patch applied")
