import { useRef, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Button } from '@/components/Button';
import { Card } from '@/components/BillParts';
import { useSession } from '@/lib/session';
import { CONFIRM_WORD, DELETED_LIST, DONE_NOTICE, FAILED_LINE, canDelete, deleteBody } from '@/lib/delete-account';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

type Answer = { status?: string; message?: string };

/** The warning screen. Nothing is deleted until the user types DELETE and presses the button; the server checks the word again. */
export default function DeleteAccount() {
  const { request, signOut } = useSession();
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const running = useRef(false); // set at once, so a double press cannot start a second delete before `busy` shows

  const back = () => (router.canGoBack() ? router.back() : router.replace('/'));

  const run = async () => {
    if (running.current || !canDelete(typed, busy)) return;
    running.current = true;
    setBusy(true);
    setProblem(null);
    const r = await request<Answer>('/me/delete', { method: 'POST', body: deleteBody() });
    if (r.ok && r.data?.status === 'deleted') {
      await signOut(DONE_NOTICE); // back to guest: the account no longer exists
      router.navigate('/');
      return;
    }
    running.current = false;
    setBusy(false);
    // A 5xx or no answer: the server rolled everything back (or never got the request), so the account is intact.
    setProblem(r.ok ? (r.data?.message ?? FAILED_LINE) : r.kind === 'http' && r.status < 500 ? r.message : r.kind === 'http' ? FAILED_LINE : r.message);
  };

  return (
    <Screen>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={back} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
          <Ionicons name="arrow-back" size={24} color={colors.navy} />
        </Pressable>
        <AppText variant="display" weight={800} accessibilityRole="header">
          Delete my account
        </AppText>
      </View>
      <Card>
        <AppText weight={700}>This cannot be undone.</AppText>
        <AppText>Deleting your account permanently removes:</AppText>
        {DELETED_LIST.map((line) => (
          <AppText key={line}>• {line}</AppText>
        ))}
        <AppText variant="caption" color={colors.muted}>
          Other people&apos;s data is not affected. You can sign up again later, as a new account.
        </AppText>
      </Card>
      <AppText>
        To confirm, type <AppText weight={800}>{CONFIRM_WORD}</AppText> in capital letters.
      </AppText>
      <TextInput
        accessibilityLabel={`Type ${CONFIRM_WORD} to confirm`}
        value={typed}
        onChangeText={(t) => {
          setTyped(t);
          setProblem(null);
        }}
        editable={!busy}
        autoCapitalize="characters"
        autoCorrect={false}
        autoComplete="off"
        placeholder={CONFIRM_WORD}
        placeholderTextColor={colors.muted}
        style={{ minHeight: MIN_TARGET, borderRadius: radii.md, borderWidth: 1, borderColor: colors.navy, paddingHorizontal: 14, color: colors.ink, backgroundColor: colors.white }}
      />
      {problem ? (
        <AppText color={colors.ink} accessibilityLiveRegion="polite">
          {problem}
        </AppText>
      ) : null}
      <Button label="Delete my account permanently" accessibilityLabel="Delete my account permanently" disabled={!canDelete(typed, busy)} loading={busy} onPress={() => void run()} />
      <Button label="Keep my account" variant="secondary" disabled={busy} onPress={back} />
    </Screen>
  );
}
