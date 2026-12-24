import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import { Pressable, ScrollView, TextInput, View } from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { FadeIn } from '@/components/FadeIn';
import { Chip } from '@/components/Chip';
import { Bubble, CardView, ChoiceList, Notice, PaymentNote, PlanOptions, PreviewNote, StepsSummary, ThinkingPanel } from '@/components/ChatParts';
import { useChat } from '@/lib/chat-context';
import { useLanguage, useTranslate } from '@/lib/language';
import { useKeyboardOpen } from '@/lib/keyboard';
import { useCart } from '@/lib/cart';
import { MAX_MESSAGE_CHARS, leftLine } from '@/lib/chat';
import { CHAT_PROMPTS } from '@/lib/prompts';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';
import { forAccount } from '@/components/LoginRequired';

function ChatScreen() {
  const { messages, sending, slow, liveSteps, send, stop, actionableId, left, blocked } = useChat();
  const { refresh } = useCart();
  const router = useRouter();
  const tr = useTranslate();
  const { pack } = useLanguage();
  const [draft, setDraft] = useState('');
  const scroller = useRef<ComponentRef<typeof ScrollView>>(null);
  // The keyboard shrinks the list; keep the newest message in view instead of leaving it hidden above the keyboard.
  const keyboardOpen = useKeyboardOpen();
  useEffect(() => {
    if (keyboardOpen) scroller.current?.scrollToEnd({ animated: true });
  }, [keyboardOpen]);

  // Leaving the screen stops the stream (the backend may still finish the turn; the chat provider re-reads the cart).
  // Coming back reads the cart again too. The callback is stable on purpose: if it changed while a turn was running,
  // React would run its cleanup and stop that turn.
  const latest = useRef({ stop, refresh });
  useEffect(() => {
    latest.current = { stop, refresh };
  });
  useFocusEffect(
    useCallback(() => {
      void latest.current.refresh();
      return () => latest.current.stop();
    }, []),
  );

  const submit = (text: string) => {
    if (sending || blocked || !text.trim()) return;
    setDraft('');
    void send(text);
  };

  // An example prompt tapped on another screen arrives as ?ask=...&n=...; each n is handled once. If a turn is
  // already running, the text goes into the box instead of being lost.
  const { ask, n } = useLocalSearchParams<{ ask?: string; n?: string }>();
  const handled = useRef<string | null>(null);
  useEffect(() => {
    if (!ask || !n || handled.current === n) return;
    handled.current = n;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reacting to a navigation request, not derivable state
    if (sending) setDraft(ask);
    else submit(ask);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once per new n
  }, [ask, n]);
  const firstPreview = messages.find((m) => m.role === 'assistant' && m.preview)?.id;
  const empty = messages.length === 0 && !sending;

  return (
    <Screen scroll={false}>
      <AppText variant="display" weight={800} accessibilityRole="header">
        Dawat AI
      </AppText>
      {/* The keyboard is handled once, by Screen (src/lib/keyboard.ts). A second KeyboardAvoidingView here would pad twice. */}
      <View style={{ flex: 1 }}>
        <ScrollView
          ref={scroller}
          style={{ flex: 1 }}
          contentContainerStyle={{ gap: 10, paddingVertical: 8 }}
          keyboardShouldPersistTaps="handled"
          onContentSizeChange={() => scroller.current?.scrollToEnd({ animated: true })}
        >
          {empty ? (
            <View style={{ gap: 10 }}>
              <AppText color={colors.muted}>Tell Dawat AI what you are craving. Nothing is ordered until you say yes.</AppText>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {(pack?.prompts ?? CHAT_PROMPTS).map((t) => (
                  <Chip key={t} label={t} selected={false} onPress={() => submit(t)} />
                ))}
              </View>
            </View>
          ) : null}

          {messages.map((m) => {
            if (m.role === 'notice') return <FadeIn key={m.id}><Notice text={m.text} tone={m.tone} onCart={m.cartLink ? () => router.navigate('/cart') : undefined} /></FadeIn>;
            if (m.role === 'user') return <FadeIn key={m.id}><Bubble m={m} /></FadeIn>;
            const active = m.id === actionableId;
            return (
              <FadeIn key={m.id} style={{ gap: 8 }}>
                <Bubble m={m} />
                {m.id === firstPreview && m.preview ? <PreviewNote name={m.preview} /> : null}
                {m.card ? <CardView card={m.card} cardText={m.cardText} active={active} onAnswer={submit} /> : null}
                {m.plans && m.plans.length > 0 ? <PlanOptions plans={m.plans} active={active} onPick={(label) => submit(`Go with ${label}`)} /> : null}
                {m.choices ? <ChoiceList choices={m.choices} active={active} onPick={(n) => submit(String(n))} /> : null}
                {m.payment ? <PaymentNote total={m.payment.grand_total} wallet={m.payment.wallet} onPay={() => router.push('/payment')} /> : null}
                <StepsSummary steps={m.steps} />
              </FadeIn>
            );
          })}
          {sending ? <ThinkingPanel steps={liveSteps} slow={slow} /> : null}
        </ScrollView>

        {leftLine(left) ? (
          <AppText variant="caption" color={colors.muted} accessibilityLiveRegion="polite" style={{ paddingBottom: 4 }}>
            {leftLine(left)}
          </AppText>
        ) : null}
        <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: 8, paddingBottom: 8 }}>
          <TextInput
            value={draft}
            onChangeText={setDraft}
            placeholder={tr(blocked ? 'Chat is paused for now' : 'Message Dawat AI')}
            placeholderTextColor={colors.muted}
            accessibilityLabel="Message Dawat AI"
            accessibilityState={{ disabled: blocked }}
            multiline
            maxLength={MAX_MESSAGE_CHARS}
            editable={!sending && !blocked}
            style={{
              flex: 1,
              minHeight: MIN_TARGET,
              maxHeight: 120,
              borderRadius: radii.md,
              backgroundColor: colors.card,
              paddingHorizontal: 16,
              paddingVertical: 10,
              color: colors.ink,
              fontSize: 15,
              borderWidth: 1.5,
              borderColor: colors.navy,
            }}
          />
          {sending ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Stop"
              onPress={stop}
              style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, borderRadius: radii.pill, backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.navy, alignItems: 'center', justifyContent: 'center' }}
            >
              <Ionicons name="stop" size={20} color={colors.navy} />
            </Pressable>
          ) : (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Send"
              accessibilityState={{ disabled: !draft.trim() || blocked }}
              disabled={!draft.trim() || blocked}
              onPress={() => submit(draft)}
              style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, borderRadius: radii.pill, backgroundColor: colors.navy, alignItems: 'center', justifyContent: 'center', opacity: draft.trim() && !blocked ? 1 : 0.55 }}
            >
              <Ionicons name="arrow-up" size={22} color={colors.white} />
            </Pressable>
          )}
        </View>
      </View>
    </Screen>
  );
}

export default forAccount(ChatScreen, 'chat', 'Log in to chat with Dawat AI. Nothing is ordered until you say yes.');
