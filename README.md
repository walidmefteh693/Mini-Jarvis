# Jarvis – Android app (Capacitor)

Native scheduled notifications: dog walks, workouts, meetings, feeding times (once / daily / weekdays / weekends / a weekday) plus a daily 5 PM grocery reminder when items are marked "Running low". They fire even when the app is closed.

## Easiest: build the APK free in the cloud (no Android Studio)
1. Unzip this folder on a computer. Create a free GitHub account and a new **private** repository.
2. Upload everything, including the hidden `.github/workflows/build.yml` file (drag the whole unzipped folder contents into "Add file > Upload files", or use "Create new file" and type the path `.github/workflows/build.yml`).
3. Open the repo's **Actions** tab > **Build APK** > **Run workflow**. Wait ~5-8 minutes.
4. Open the finished run, download the **jarvis-apk** artifact, unzip it to get `app-debug.apk`.
5. Send the APK to your phone, open it and allow "install unknown apps" when asked.

## Or build locally (Node 20+, JDK 21, Android Studio)
```
npm install
npx cap add android
# add inside android/app/src/main/AndroidManifest.xml, before </manifest>:
#   <uses-permission android:name="android.permission.SCHEDULE_EXACT_ALARM"/>
#   <uses-permission android:name="android.permission.USE_EXACT_ALARM"/>
npx cap sync android
npx cap open android      # Build > Build APK(s)
```

## On your phone
- Allow notifications when the app asks.
- For on-time reminders: Settings > Apps > Jarvis > Battery > Unrestricted, and allow "Alarms & reminders" if offered.

## Updating the app
Edit `www/index.html`, then rebuild (re-run the workflow, or `npx cap sync android`).
Data is stored on the device only. Debug APKs are for personal use.
