// Example requests shown on empty screens. Tapping one only sends it as the user's own message in Dawat AI; it is
// the same as typing it. They name no restaurant, dish price or total, so nothing here can be mistaken for data.

/** Shown on the empty chat. */
export const CHAT_PROMPTS = ['Biryani for 2, less spicy', '₹500, spicy, veg for 2', 'Veg biryani chahiye, 2 log', 'What is in my cart?'] as const;

/** Shown where there is nothing yet (cart, orders): ways to start that need no cart. */
export const START_PROMPTS = ['Biryani for 2, less spicy', '₹500, spicy, veg for 2'] as const;

/** The route that opens Dawat AI and sends `text` once. `n` makes each tap a new request, even for the same text. */
export function askRoute(text: string, n: number = Date.now()) {
  return { pathname: '/chat' as const, params: { ask: text, n: String(n) } };
}
