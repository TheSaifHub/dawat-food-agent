// Real dish ratings (v1.1 feature 2B, D-117). Every number comes from the server; the app counts and averages nothing.
// A server without the feature sends none of these fields, and then nothing about ratings is drawn.
import type { Request } from './payments';

/** The label Saif approved (D-114). Shown wherever a score or the rating stars are. */
export const RATINGS_LABEL = 'Rated by Dawat testers; dishes and deliveries are simulated';
/** The menu sits under a real restaurant's name, so it also says whose score this is not. */
export const RATINGS_SCOPE = 'Scores are for the dish across Dawat, not this restaurant.';
export const NO_RATINGS = 'No ratings yet';

/** One dish's score on a menu. */
/** `count` is people, not ratings: each person counts once, with the stars of their latest order (D-117). */
export type DishRating = { average: number | null; count: number };
/** The signed-in person's own stars for one dish of one order. */
export type MyRating = { stars: number; can_edit: boolean; edit_until: string };

/** "4.3 (12)", "No ratings yet", or null (draw nothing) when the server sent no score or one that makes no sense. */
export function ratingText(r: DishRating | null | undefined): { text: string; spoken: string; rated: boolean } | null {
  if (!r || !Number.isInteger(r.count) || r.count < 0) return null;
  if (r.count === 0) return { text: NO_RATINGS, spoken: NO_RATINGS, rated: false };
  if (typeof r.average !== 'number' || !(r.average >= 1 && r.average <= 5)) return null;
  const avg = r.average.toFixed(1);
  return { text: `${avg} (${r.count})`, spoken: `Rated ${avg} out of 5 from ${r.count} ${r.count === 1 ? 'person' : 'people'}`, rated: true };
}

export const starWord = (n: number): string => `${n} ${n === 1 ? 'star' : 'stars'}`;

/** When the one change runs out, in the phone's own time, e.g. "24 Dec, 6:20 pm"; null if the date is not readable. */
export function editUntil(r: MyRating): string | null {
  const d = new Date(r.edit_until);
  return Number.isNaN(d.getTime()) ? null : d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}

export type RateResult =
  | { kind: 'saved'; rating: MyRating }
  | { kind: 'refused'; rating: MyRating | null; message: string }
  | { kind: 'error'; message: string };

const asRating = (v: unknown): MyRating | null => {
  const r = v as MyRating | null | undefined;
  return r && Number.isInteger(r.stars) && r.stars >= 1 && r.stars <= 5 && typeof r.can_edit === 'boolean' ? r : null;
};

/** Sends the stars once: POST for a first rating, PUT for the one change. Sends the dish line and the stars, nothing else. */
export async function sendRating(request: Request, orderId: string, itemId: string, stars: number, change: boolean): Promise<RateResult> {
  const r = await request<{ status: string; rating?: unknown }>(`/orders/${encodeURIComponent(orderId)}/ratings`, {
    method: change ? 'PUT' : 'POST',
    body: { item_id: itemId, stars },
  });
  if (r.ok) {
    const rating = asRating(r.data?.rating);
    return r.data?.status === 'ok' && rating ? { kind: 'saved', rating } : { kind: 'error', message: "That didn't work. Please try again." };
  }
  // no answer: it may or may not have been saved. Saving the same stars again is safe (the server changes nothing the second time)
  if (r.kind !== 'http') return { kind: 'error', message: `${r.message} You can safely press Save again.` };
  const b = (r.data ?? {}) as { status?: string; rating?: unknown };
  if (r.status === 409 && b.status === 'rating_locked') return { kind: 'refused', rating: asRating(b.rating), message: 'This rating is locked. It can be changed once, within 24 hours.' };
  if (r.status === 409 && b.status === 'already_rated') return { kind: 'refused', rating: asRating(b.rating), message: 'You have already rated this dish. Your earlier stars are shown.' };
  if (r.status === 404 || r.status === 503) return { kind: 'error', message: "Ratings aren't available right now. Nothing was saved." };
  return { kind: 'error', message: r.message };
}
