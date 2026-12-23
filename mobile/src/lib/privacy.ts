// The privacy notice (R3, Session 39, D-100). Plain, short and true: every line below is checked against what the app and
// backend really do (tests/privacy.test.tsx). If a feature changes what is stored, change this text in the same commit.

export type PrivacySection = { title: string; lines: readonly string[] };

export const PRIVACY_SECTIONS: readonly PrivacySection[] = [
  {
    title: 'What Dawat stores about you',
    lines: [
      'Your name, and the email address or phone number you sign in with.',
      'Your cart, your orders, their (simulated) payment records, and the stars you give dishes. Others see only a dish\'s average and count.',
      'Your test wallet: its balance and its history of test top-ups, payments and refunds.',
      'Your chats with Dawat AI, and how many messages you have sent today.',
      'Preferences and addresses you save.',
    ],
  },
  {
    title: 'Why',
    lines: [
      'Only to run the app: to sign you in, keep your cart, show your orders and let Dawat AI remember what you asked for.',
      'To write its replies, Dawat AI sends the text of your chat to an AI service (Google Gemini, or Groq as a backup).',
      'We do not sell your data, show ads or run analytics.',
    ],
  },
  {
    title: 'This is a demo',
    lines: [
      'Menus, prices, orders, payments and delivery tracking are all simulated. No real money moves and no food is delivered.',
      'The test wallet holds test money only. It cannot be paid out or turned into real money.',
      'Restaurant names and locations come from OpenStreetMap contributors. Dawat is not connected to any restaurant.',
      'Please do not type real card details, passwords or other private information into the chat.',
    ],
  },
  {
    title: 'Deleting your data',
    lines: [
      'Go to Profile, then Delete my account. You type DELETE to confirm.',
      'This permanently removes your profile, cart, orders, dish ratings, payment records, test wallet, chats, preferences, addresses and your sign-in. Your stars leave the averages too. It cannot be undone.',
    ],
  },
];

export const PRIVACY_TITLE = 'Privacy';
