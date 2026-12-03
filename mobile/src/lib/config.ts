// Public settings only. EXPO_PUBLIC_* values are embedded in the app bundle (docs/MOBILE_RULES.md rule 4).
export const API_URL: string = process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000';

// Public Supabase values, used only to renew a real sign-in (lib/tokenRefresh.ts). Both are empty in local mode.
export const SUPABASE_URL: string = (process.env.EXPO_PUBLIC_SUPABASE_URL || '').replace(/\/+$/, '');
export const SUPABASE_PUBLISHABLE_KEY: string = process.env.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY || '';
