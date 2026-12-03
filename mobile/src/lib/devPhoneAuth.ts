// The LOCAL fake for phone sign-in (D-088). Imported ONLY by components/DevLoginPanel.tsx, which is itself only ever
// required from the inline build-time condition in app/welcome.tsx, so a release build never contains this file.
// `npm run check:release` fails if the route below appears in a release bundle.
// It talks to the backend's /dev/auth/phone routes (local database, dev login on). Nothing is sent to any phone.

import { api } from './api';
import type { DemoPhones, PhoneAuthProvider } from './phoneAuth';

export const devPhoneAuth: PhoneAuthProvider = {
  async demo(): Promise<DemoPhones | null> {
    const r = await api<DemoPhones>('/dev/auth/phone/demo', { timeoutMs: 20_000 });
    return r.ok && Array.isArray(r.data.numbers) && r.data.numbers.length > 0 && typeof r.data.code === 'string' ? r.data : null;
  },
  async requestCode(phone) {
    const r = await api('/dev/auth/phone/start', { method: 'POST', body: { phone }, timeoutMs: 20_000 });
    return r.ok ? { ok: true, data: null } : { ok: false, message: r.message };
  },
  async verifyCode(phone, code) {
    const r = await api<{ access_token: string }>('/dev/auth/phone/verify', { method: 'POST', body: { phone, code }, timeoutMs: 20_000 });
    return r.ok ? { ok: true, data: { accessToken: r.data.access_token } } : { ok: false, message: r.message };
  },
};
