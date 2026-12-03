// Signing in with a mobile number (D-088): the pure parts, shared by every provider.
//
// DEMO MODE ONLY. Dawat never sends a real SMS (Rs 0 budget). A provider answers for a small pool of fixed demo numbers
// and one fixed code: today the local fake (lib/devPhoneAuth.ts, local mode only); at deploy Supabase's test phone
// numbers, which Saif checks. If real phone sign-in would need a paid SMS provider, the phone option is not shown in a
// release build: no provider, no button.

export type PhoneResult<T> = { ok: true; data: T } | { ok: false; message: string };

export type DemoPhones = { numbers: string[]; code: string };

export type PhoneAuthProvider = {
  /** The demo numbers and code, for the on-screen hint. null if they cannot be loaded (the hint is then left out). */
  demo: () => Promise<DemoPhones | null>;
  /** "Sends" the code. `phone` is E.164 (+91XXXXXXXXXX). */
  requestCode: (phone: string) => Promise<PhoneResult<null>>;
  /** Checks the code and returns the sign-in. `refreshToken` is only there for a real (Supabase) sign-in. */
  verifyCode: (phone: string, code: string) => Promise<PhoneResult<{ accessToken: string; refreshToken?: string | null }>>;
};

export const CODE_LENGTH = 6;

/**
 * What the user typed, as +91XXXXXXXXXX, or null if it is not an Indian mobile number.
 * Accepts spaces, dashes, brackets and a +91 / 91 / 0 prefix. An Indian mobile number is 10 digits starting 6 to 9.
 */
export function normalizePhone(input: string): string | null {
  let digits = input.replace(/[\s\-().]/g, '');
  if (!/^\+?\d+$/.test(digits)) return null;
  if (digits.startsWith('+')) {
    if (!digits.startsWith('+91')) return null;
    digits = digits.slice(3);
  } else if (digits.length === 12 && digits.startsWith('91')) digits = digits.slice(2);
  else if (digits.length === 11 && digits.startsWith('0')) digits = digits.slice(1);
  return /^[6-9]\d{9}$/.test(digits) ? `+91${digits}` : null;
}

/** +919000000001 -> "+91 90000 00001" (for showing; the E.164 form is what is sent). */
export function formatPhone(e164: string): string {
  const m = /^\+91(\d{5})(\d{5})$/.exec(e164);
  return m ? `+91 ${m[1]} ${m[2]}` : e164;
}

export const isCode = (code: string): boolean => code.length === CODE_LENGTH && /^[0-9]+$/.test(code);

/** Only digits, at most CODE_LENGTH of them: what the code box keeps from whatever was typed or pasted. */
export const cleanCode = (raw: string): string => raw.replace(/\D/g, '').slice(0, CODE_LENGTH);
