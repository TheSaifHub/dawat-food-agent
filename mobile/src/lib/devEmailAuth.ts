// The LOCAL fake for email sign-in (R1, Session 38). Imported ONLY by components/DevLoginPanel.tsx, which is itself only
// ever required from the inline build-time condition in app/welcome.tsx, so a release build never contains this file.
// `npm run check:release` fails if the route below appears in a release bundle.
// It talks to the backend's /dev/auth/email routes (local database, dev login on). Nothing is ever emailed.

import { api } from './api';
import { EMAIL_MESSAGES, type EmailAuthProvider } from './emailAuth';

export const devEmailAuth: EmailAuthProvider = {
  async requestCode(email) {
    const r = await api('/dev/auth/email/start', { method: 'POST', body: { email }, timeoutMs: 20_000 });
    if (r.ok) return { ok: true, data: null };
    return { ok: false, kind: r.kind === 'http' ? 'invalid_email' : 'offline', message: r.kind === 'http' ? r.message : EMAIL_MESSAGES.offline };
  },
  async verifyCode(email, code) {
    const r = await api<{ access_token: string }>('/dev/auth/email/verify', { method: 'POST', body: { email, code }, timeoutMs: 20_000 });
    if (r.ok) return { ok: true, data: { accessToken: r.data.access_token, refreshToken: null } };
    return { ok: false, kind: r.kind === 'http' ? 'wrong_code' : 'offline', message: r.kind === 'http' ? r.message : EMAIL_MESSAGES.offline };
  },
};
