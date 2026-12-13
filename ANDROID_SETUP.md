# Fieldwise Android setup

The original ZIP's files are preserved byte-for-byte. The Android folder adds a native launcher and WebView; the original Python backend must run separately. This is not an offline, self-contained Android port. The app source has not been compiled or tested on an Android device in the delivery environment.

## 1. Start the backend on your Mac

If you already run Fieldwise, use your existing Python 3.11 virtual environment and existing project folder (to retain your accounts and reports). Copy `start_android_backend.py` into that folder. Otherwise open Terminal in this extracted folder and run:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-disease.txt -r requirements-disease.txt
```

The trained models are included; do not retrain them. Set your existing secret if you have one, otherwise generate a new one (keep it private and reuse it). Optionally set your existing OPENAI_API_KEY as before.

```sh
export FLASK_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python start_android_backend.py
```

Use only on a trusted private network. HTTP does not encrypt passwords, photos or reports. Do not expose the Flask development server to the public internet. For remote access, use a properly secured HTTPS deployment with persistent data storage and production hardening, as described in the original README. Never embed your OpenAI API key in the Android app.

## 2. Build an APK

Install Android Studio, JDK 17 and Android SDK Platform 35. Open the `android` folder in Android Studio, allow Gradle sync (AGP 8.7.3, Gradle 8.9). If prompted for a Gradle distribution, choose Gradle 8.9; this source package does not include a Gradle wrapper binary.

For a physical phone, connect the Mac and Android phone to the same Wi-Fi. On your Mac run `ipconfig getifaddr en0` (or check Wi-Fi settings for the IP). Open `android/gradle.properties` and replace the example IP with your Mac's actual IP. First verify that `http://YOUR_MAC_IP:5000/` opens on your phone. Permit incoming connections on the Mac firewall if necessary. For the Android Studio emulator, use `http://10.0.2.2:5000/` instead.

In Android Studio choose Build > Generate App Bundles or APKs > Generate APKs (menu wording may vary). The debug APK will be at `android/app/build/outputs/apk/debug/app-debug.apk`. Alternatively with Gradle 8.9 installed, from the android folder run `gradle assembleDebug`.

Transfer the APK to your phone and install it (allow installation from the selected source if prompted). Open Fieldwise from its launcher icon. No Chrome window is needed. The Mac must remain running and reachable for LAN operation. For access anywhere, set FIELDWISE_URL to your secured HTTPS backend and rebuild.

## 3. Verify before distributing

- Register, sign in, sign out, and confirm existing accounts if using existing database.
- Run soil screening and crop predictions; compare with browser results for the same values.
- Upload a JPG, PNG or WebP via the Android file chooser and run disease screening.
- Check weather, assistant (with and without key), language selector, costs and charts.
- Download a PDF while signed in and open the completed download notification. Downloads are stored in app-specific external Downloads.
- Check back navigation and network reconnect behavior.

No database was supplied in the original ZIP; use the existing backend folder to preserve data already created on your Mac. The Android launcher icon is newly added; the web interface and model files are unchanged. The app uses the existing responsive layout, not a redesigned native UI.
