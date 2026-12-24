import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { router, type Href } from 'expo-router';
import Constants from 'expo-constants';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Avatar } from '@/components/Avatar';
import { Button } from '@/components/Button';
import { Chip } from '@/components/Chip';
import { AreaPicker } from '@/components/AreaPicker';
import { OsmCredit } from '@/components/OsmCredit';
import { PhotoCredits } from '@/components/PhotoCredits';
import { Loading, ErrorBox } from '@/components/LoadState';
import { Card } from '@/components/BillParts';
import { WalletHistory, WalletTile } from '@/components/WalletParts';
import { RazorpayAddMoney } from '@/components/RazorpayPay';
import { useLanguage } from '@/lib/language';
import { useSession } from '@/lib/session';
import { useUserLoad } from '@/lib/userload';
import { isWalletView, type WalletView } from '@/lib/wallet';
import {
  PREF_KEYS,
  PREF_OPTIONS,
  PREF_TITLES,
  prefBody,
  prefPath,
  signInLine,
  type Addresses,
  type Pref,
  type PrefKey,
  type Prefs,
} from '@/lib/account';
import { colors } from '@/theme/tokens';
import { forAccount } from '@/components/LoginRequired';

type Answer = { status?: string; message?: string };

// v1 is wallet-only: Add money (and its fixed test cards) is required only in a development build; see payment.tsx.
/* eslint-disable @typescript-eslint/no-require-imports -- on purpose: Metro removes the branch from a release bundle */
const AddMoneySheet: typeof import('@/components/AddMoneySheet').AddMoneySheet | null = __DEV__ ? require('@/components/AddMoneySheet').AddMoneySheet : null;
/* eslint-enable @typescript-eslint/no-require-imports */

function Profile() {
  const { state, signOut, request } = useSession();
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const prefs = useUserLoad<Prefs>('/me/preferences', ['ok']);
  const addresses = useUserLoad<Addresses>('/me/addresses');
  const wallet = useUserLoad<WalletView>('/wallet?limit=20', ['ok']);
  const name = state.status === 'signedIn' ? state.me.display_name : '';
  const how = state.status === 'signedIn' ? signInLine(state.me) : null;

  // Settings saves are explicit (the user pressed a choice), so they go straight to the settings route. The body is
  // {value} only: no source, no user id. The server decides the rest; the list is re-read from the server afterwards.
  const change = async (key: PrefKey, value: string | number | null): Promise<string | null> => {
    const r =
      value === null
        ? await request<Answer>(prefPath(key), { method: 'DELETE' })
        : await request<Answer>(prefPath(key), { method: 'PUT', body: prefBody(value) });
    if (!r.ok) return r.message;
    if (r.data?.status && r.data.status !== 'ok') return r.data.message ?? "That didn't work. Please try again.";
    prefs.reload();
    return null;
  };

  return (
    <Screen
      onRefresh={() => {
        prefs.reload();
        addresses.reload();
        wallet.reload();
      }}
    >
      <AppText variant="display" weight={800} accessibilityRole="header">
        Profile
      </AppText>
      {name ? (
        <Card>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
            <Avatar name={name} />
            <View style={{ flex: 1 }}>
              <AppText variant="title" weight={700} verbatim>
                {name}
              </AppText>
              {how ? (
                <AppText variant="caption" color={colors.muted}>
                  {how.text}
                </AppText>
              ) : null}
              {how?.masked ? (
                <AppText variant="caption" color={colors.muted} accessibilityLabel={how.spoken ?? undefined}>
                  {how.masked}
                </AppText>
              ) : null}
            </View>
          </View>
        </Card>
      ) : null}

      <AppText variant="title" weight={800} accessibilityRole="header">
        Test wallet
      </AppText>
      {wallet.status === 'loading' ? <Loading slow={wallet.slow} /> : null}
      {wallet.status === 'error' ? <ErrorBox message={wallet.message} onRetry={wallet.reload} /> : null}
      {wallet.status === 'ok' && !isWalletView(wallet.data) ? <ErrorBox message="The wallet didn't load. Please try again." onRetry={wallet.reload} /> : null}
      {wallet.status === 'ok' && isWalletView(wallet.data) ? (
        <>
          <WalletTile wallet={wallet.data} onAdd={AddMoneySheet ? () => setAdding(true) : undefined} />
          {AddMoneySheet ? <AddMoneySheet visible={adding} wallet={wallet.data} onClose={() => setAdding(false)} onAdded={() => wallet.reload()} /> : null}
          <RazorpayAddMoney wallet={wallet.data} onAdded={() => wallet.reload()} />

          <AppText variant="title" weight={700} accessibilityRole="header">
            Recent wallet activity
          </AppText>
          <WalletHistory transactions={wallet.data.transactions} />
        </>
      ) : null}

      <AppText variant="title" weight={800} accessibilityRole="header">
        Saved preferences
      </AppText>
      <AppText variant="caption" color={colors.muted}>
        Dawat AI uses these when it plans and orders for you. It only saves one when you ask.
      </AppText>
      {prefs.status === 'loading' ? <Loading slow={prefs.slow} /> : null}
      {prefs.status === 'error' ? <ErrorBox message={prefs.message} onRetry={prefs.reload} /> : null}
      {prefs.status === 'ok'
        ? PREF_KEYS.map((key) => <PrefRow key={key} prefKey={key} saved={prefs.data.preferences?.[key]} change={change} />)
        : null}

      <LanguageSetting />

      <AppText variant="title" weight={800} accessibilityRole="header">
        Addresses
      </AppText>
      {addresses.status === 'loading' ? <Loading slow={addresses.slow} /> : null}
      {addresses.status === 'error' ? <ErrorBox message={addresses.message} onRetry={addresses.reload} /> : null}
      {addresses.status === 'ok' && addresses.data.addresses.length === 0 ? <AppText color={colors.muted}>No saved addresses.</AppText> : null}
      {addresses.status === 'ok'
        ? addresses.data.addresses.map((a) => (
            <Card key={a.address_id}>
              <AppText weight={700} verbatim>
                {a.label}
                {a.is_default ? ' · Default' : ''}
              </AppText>
              <AppText>{a.line1}</AppText>
              <AppText variant="caption" color={colors.muted}>
                {a.area}
              </AppText>
            </Card>
          ))
        : null}
      {addresses.status === 'ok' ? (
        <AppText variant="caption" color={colors.muted}>
          Addresses cannot be edited in the app yet.
        </AppText>
      ) : null}

      <AppText variant="title" weight={800} accessibilityRole="header">
        About Dawat
      </AppText>
      <AppText variant="caption" color={colors.muted}>
        Dawat is a showcase app. Restaurant names and locations are real, from OpenStreetMap. Menus, prices, orders and payments are simulated, no food is delivered and no real money is charged. Dawat is not affiliated with any restaurant.
      </AppText>
      <AppText variant="caption" color={colors.muted}>{`Version ${Constants.expoConfig?.version ?? ''}`}</AppText>
      <Button label="Read the welcome note again" variant="secondary" onPress={() => router.push('/intro' as Href) /* typed routes regenerate when Metro next starts */} />
      <Button label="Privacy" accessibilityLabel="Read the privacy notice" variant="secondary" onPress={() => router.push('/privacy')} />
      <OsmCredit />
      <PhotoCredits />

      <Button label="Delete my account" accessibilityLabel="Delete my account" variant="secondary" onPress={() => router.push('/delete-account')} />
      <Button
        label="Sign out"
        variant="secondary"
        loading={busy}
        onPress={async () => {
          setBusy(true);
          await signOut();
          router.navigate('/'); // a signed-out visitor is a guest: back to Home, not to a log-in wall
        }}
      />
    </Screen>
  );
}

/** The language of the screens, kept on this phone. Drawn only while the server offers an extra language (D-119). */
function LanguageSetting() {
  const { pack, offered, choose, check } = useLanguage();
  useEffect(() => check(), [check]);
  if (offered.length === 0) return null;
  return (
    <>
      <AppText variant="title" weight={800} accessibilityRole="header">
        App language
      </AppText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label="English" selected={pack === null} onPress={() => choose(null)} />
        {offered.map((o) => (
          <Chip key={o.code} label={`${o.native} (${o.name})${o.preview ? ' · Preview' : ''}`} selected={pack?.code === o.code} onPress={() => choose(o.code)} />
        ))}
      </View>
      <AppText variant="caption" color={colors.muted}>
        {`This changes the words on the screens, on this phone only. Dawat AI answers in the language you write in.${offered.some((o) => o.preview) ? ' Preview: a native speaker has not checked it yet, so some words may be wrong and some stay in English.' : ''}`}
      </AppText>
    </>
  );
}

/** One saved preference: what the server says is saved, how it was saved, and Edit / Forget. */
function PrefRow({ prefKey, saved, change }: { prefKey: PrefKey; saved: Pref | undefined; change: (k: PrefKey, v: string | number | null) => Promise<string | null> }) {
  const title = PREF_TITLES[prefKey];
  const [editing, setEditing] = useState(false);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const run = async (value: string | number | null) => {
    setBusy(true);
    setProblem(null);
    const failed = await change(prefKey, value);
    setBusy(false);
    if (failed) setProblem(failed);
    else setEditing(false);
  };

  return (
    <Card>
      <AppText weight={700}>{title}</AppText>
      <AppText>{saved ? saved.label : 'Not saved'}</AppText>
      {saved ? (
        <AppText variant="caption" color={colors.muted}>
          Saved
        </AppText>
      ) : null}
      {editing && prefKey !== 'default_area' ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {PREF_OPTIONS[prefKey].map((o) => (
            <Chip key={String(o.value)} label={o.label} selected={saved?.value === o.value} onPress={() => void run(o.value)} />
          ))}
        </View>
      ) : null}
      {problem ? (
        <AppText color={colors.ink} accessibilityLiveRegion="polite">
          {problem}
        </AppText>
      ) : null}
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Button
          label={editing && prefKey !== 'default_area' ? 'Cancel' : saved ? 'Edit' : 'Add'}
          accessibilityLabel={editing && prefKey !== 'default_area' ? `Cancel editing ${title}` : `${saved ? 'Edit' : 'Add'} ${title}`}
          variant="secondary"
          disabled={busy}
          onPress={() => {
            setProblem(null);
            if (prefKey === 'default_area') setPicking(true);
            else setEditing((e) => !e);
          }}
          style={{ flex: 1 }}
        />
        {saved ? (
          <Button label="Forget" accessibilityLabel={`Forget ${title}`} variant="secondary" loading={busy} onPress={() => void run(null)} style={{ flex: 1 }} />
        ) : null}
      </View>
      {prefKey === 'default_area' ? (
        <AreaPicker
          visible={picking}
          onClose={() => setPicking(false)}
          onPick={(a) => {
            setPicking(false);
            void run(a.name);
          }}
        />
      ) : null}
    </Card>
  );
}

export default forAccount(Profile, 'profile', 'Log in to see your profile, your saved preferences and your name.');
