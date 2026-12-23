// Delete my account (R2, Session 39, D-099). Pure helpers so a test can read the rules.
//
// The app sends ONLY {confirm: "DELETE"}: no user id (the server takes it from the sign-in token), no list of what to delete.

export const CONFIRM_WORD = 'DELETE';

/** What gets deleted, in plain words. The screen lists exactly these; a test keeps the list honest. */
export const DELETED_LIST = [
  'Your profile: name, and the email or phone number you signed in with',
  'Your cart',
  'Your orders and their payment records',
  'The stars you gave dishes (the averages are worked out again without them)',
  'Your test wallet and its history (test money only)',
  'Your Dawat AI chats and messages',
  'Your saved preferences and addresses',
  'Your sign-in itself',
] as const;

/** The button is live only when the box holds exactly DELETE (capitals, no spaces) and nothing is running. */
export const canDelete = (typed: string, busy: boolean): boolean => !busy && typed === CONFIRM_WORD;

export const deleteBody = () => ({ confirm: CONFIRM_WORD });

export const FAILED_LINE = "We couldn't finish deleting your account. Some of it may already be deleted. Please try again in a minute.";
export const DONE_NOTICE = 'Your account and its data were deleted.';
