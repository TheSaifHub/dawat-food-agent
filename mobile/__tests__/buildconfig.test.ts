// Guards the build setup: the release APK profile can never carry the dev-login switch, the development profile is separate,
// and every file app.json points at exists.
declare const __dirname: string;
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..');
const read = (f: string) => JSON.parse(fs.readFileSync(path.join(root, f), 'utf8'));
const app = read('app.json').expo;
const eas = read('eas.json');

describe('build configuration', () => {
  test('the release apk profile is an APK, is not a development client, and has no dev-login switch', () => {
    const p = eas.build.apk;
    expect(p.android.buildType).toBe('apk');
    expect(p.developmentClient).toBeUndefined();
    expect(JSON.stringify(p)).not.toMatch(/DEV_LOGIN/);
    // v1.0.0 is versionCode 1 (set by hand in app.json; every later build bumps it by hand, nothing rewrites it).
    expect(p.autoIncrement).toBeUndefined();
    expect(p.channel).toBe('production');
    expect(p.distribution).toBe('internal');
    // The public values come from the EAS "production" environment (set in the dashboard), never from this file.
    expect(p.environment).toBe('production');
    expect(p.env).toBeUndefined();
    expect(JSON.stringify(p)).not.toMatch(/EXPO_PUBLIC|supabase|https?:/i);  });
  test('the development profile is a separate development client and is the only one with the dev login', () => {
    expect(eas.build.development.developmentClient).toBe(true);
    expect(eas.build.development.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN).toBe('1');
    const others = Object.keys(eas.build).filter((k) => k !== 'development');
    for (const k of others) expect(JSON.stringify(eas.build[k])).not.toMatch(/DEV_LOGIN/);
  });
  test('versions are read from the project and no secret-looking value is in eas.json', () => {
    expect(eas.cli.appVersionSource).toBe('local');
    expect(JSON.stringify(eas)).not.toMatch(/secret|password|token|keystore/i);
  });
  test('package name, version and version code are set', () => {
    expect(app.name).toBe('Dawat AI');
    expect(app.android.package).toBe('com.saifibrahim.dawatai'); // permanent: it can never change after the first install
    expect(app.version).toBe('1.0.0');
    expect(app.android.versionCode).toBe(1);
  });
  test('updates: expo-updates is installed, the runtime version follows the app version, only the permissions we use', () => {
    expect(app.runtimeVersion).toEqual({ policy: 'appVersion' });
    expect(app.plugins).toContain('expo-updates');
    const pkg = read('package.json').dependencies;
    expect(pkg['expo-updates']).toMatch(/^\d/);
    expect(pkg['react-native-webview']).toMatch(/^\d/);
    expect(app.android.permissions.sort()).toEqual(['android.permission.INTERNET', 'android.permission.VIBRATE']);
    expect(app.android.blockedPermissions).toEqual(expect.arrayContaining(['android.permission.SYSTEM_ALERT_WINDOW', 'android.permission.RECORD_AUDIO']));
  });
  test('the icon, adaptive icon and splash files exist and are square PNGs of the same size', () => {
    const splash = app.plugins.find((p: unknown) => Array.isArray(p) && p[0] === 'expo-splash-screen')[1];
    const files = [app.icon, app.android.adaptiveIcon.foregroundImage, app.android.adaptiveIcon.monochromeImage, splash.image];
    for (const f of files) {
      const buf = fs.readFileSync(path.join(root, f));
      expect(buf.subarray(1, 4).toString()).toBe('PNG');
      expect([buf.readUInt32BE(16), buf.readUInt32BE(20)]).toEqual([1024, 1024]);
    }
    expect(app.android.adaptiveIcon.backgroundColor).toBe('#21364B');
    expect(splash.backgroundColor).toBe('#21364B');
  });
});
