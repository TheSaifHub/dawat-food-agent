// The app language (v1.1 feature 3, D-119): off unless the server offers it, English untouched, and the words that must stay exact.
import { useEffect } from 'react';
import { Text } from 'react-native';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import * as Font from 'expo-font';
import * as SecureStore from 'expo-secure-store';
import { FONTS, PACKS, packForScript, packOf } from '@/lang';
import { AppText } from '@/components/AppText';
import { Bubble, CardView, PlanOptions, PreviewNote } from '@/components/ChatParts';
import { Button } from '@/components/Button';
import { Chip } from '@/components/Chip';
import { Tile } from '@/components/Tile';
import { SHOWCASE_NOTE } from '@/components/ShowcaseNote';
import { LanguageProvider, readOffered, useLanguage } from '@/lib/language';
import { translate } from '@/lib/translate';
import { WALLET_LABEL } from '@/lib/wallet';
import { NO_RATINGS, RATINGS_LABEL, RATINGS_SCOPE } from '@/lib/ratings';
import { INTRO_POINTS } from '@/lib/intro';

declare const __dirname: string;
/* eslint-disable @typescript-eslint/no-require-imports */
const { readFileSync, readdirSync, statSync } = require('fs');
const { join } = require('path');
/* eslint-enable @typescript-eslint/no-require-imports */

jest.mock('expo-secure-store', () => ({ getItemAsync: jest.fn(async () => null), setItemAsync: jest.fn(async () => {}), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-font', () => ({ ...jest.requireActual('expo-font'), loadAsync: jest.fn(async () => {}) }));

const ta = packOf('ta')!;
const store = SecureStore as unknown as Record<'getItemAsync' | 'setItemAsync' | 'deleteItemAsync', jest.Mock>;
const loadAsync = Font.loadAsync as jest.Mock;
const OFFER = { status: 'ok', languages: [{ code: 'ta', name: 'Tamil', native: 'தமிழ்', preview: true }] };
const answer = (status: number, body: unknown) => ((globalThis as { fetch: unknown }).fetch = jest.fn(async () => ({ ok: status < 400, status, text: async () => JSON.stringify(body) })));

function Setting() {
  const { offered, choose, check } = useLanguage();
  useEffect(() => check(), [check]);
  return (
    <>
      <Text testID="offered">{offered.map((o) => o.code).join()}</Text>
      <Text onPress={() => choose('ta')}>pick</Text>
      <Text onPress={() => choose(null)}>english</Text>
      <AppText testID="word">Your cart</AppText>
    </>
  );
}
const word = () => screen.getByTestId('word').props.children;
const show = async (ui: React.ReactElement) => {
  await render(<LanguageProvider>{ui}</LanguageProvider>);
  await act(async () => {});
};
const inTamil = async (ui: React.ReactElement) => {
  store.getItemAsync.mockResolvedValueOnce('ta');
  await show(ui);
};

beforeEach(() => {
  jest.clearAllMocks();
  answer(200, OFFER);
});

describe('translate', () => {
  it('leaves everything alone in English, and text without a translation in any language', () => {
    for (const t of ['Your cart', 'Pay ₹300', '1.2 km · 3 restaurants', '']) expect(translate(t, null)).toBe(t);
    expect(translate('Chicken Dum Biryani', ta)).toBe('Chicken Dum Biryani');
  });
  it('fills slots without ever changing a number, an amount or a place', () => {
    expect(translate('Pay ₹1234', ta)).toBe('₹1234 செலுத்து');
    expect(translate('Restaurants near HITEC City', ta)).toBe('HITEC City அருகிலுள்ள உணவகங்கள்');
    expect(translate('Sort: Price', ta)).toBe('வரிசை: விலை');
    expect(translate('How Dawat AI got this · 3 steps', ta)).toBe('Dawat AI இதை எப்படிக் கண்டறிந்தது · 3 படிகள்');
    expect(translate('Added $& and $1 to your cart.', ta)).toBe('$& and $1 கார்ட்டில் சேர்க்கப்பட்டது.');
    expect(translate('Paradise restaurants', ta)).toBe('Paradise restaurants'); // {n} is a number, not a name
    expect(translate('Pay everything', ta)).toBe('Pay everything'); // {rs} is an amount
    expect(translate('constructor', ta)).toBe('constructor');
  });
});

describe('every language pack', () => {
  const files = (d: string): string[] => readdirSync(d).flatMap((f: string) => (statSync(join(d, f)).isDirectory() ? files(join(d, f)) : /\.tsx?$/.test(f) ? [join(d, f)] : []));
  const source = files(join(__dirname, '..', 'src')).filter((f) => !/[\\/]lang[\\/]/.test(f)).map((f) => readFileSync(f, 'utf8')).join('\n').replace(/&apos;/g, "'").replace(/\s+/g, ' ');
  it.each(PACKS.map((p) => [p.code, p] as const))('%s: each key is real screen text, each slot is kept, and a font exists', (_code, p) => {
    for (const [en, to] of Object.entries(p.text)) {
      for (const piece of en.split(/\{\w+\}/)) if (/[A-Za-z]{2}/.test(piece)) expect(source).toContain(piece.replace(/₹$/, '').trim());
      expect((to.match(/\{\w+\}/g) ?? []).sort()).toEqual((en.match(/\{\w+\}/g) ?? []).sort());
      expect(to.match(/\d+/g)).toEqual(en.match(/\d+/g));
      expect(packForScript(to)?.code).toBe(p.code);
    }
    expect(FONTS[p.code]).toBeTruthy();
    expect(p.prompts.length).toBeGreaterThan(1);
  });
  it.each(PACKS.map((p) => [p.code, p] as const))('%s: the honesty lines stay in English until a native speaker approves them', (_code, p) => {
    for (const t of [SHOWCASE_NOTE, WALLET_LABEL, RATINGS_LABEL, RATINGS_SCOPE, NO_RATINGS, '© OpenStreetMap contributors', 'Demo: progress is simulated.', ...INTRO_POINTS]) expect(translate(t, p)).toBe(t);
    expect(Object.keys(p.text).filter((k) => /real money|simulated|test payment|test wallet|OpenStreetMap|Rated by/i.test(k))).toEqual([]);
  });
});

describe('what the server offers', () => {
  it('keeps only languages this app has words for, and treats an unclear preview flag as a preview', () => {
    expect(readOffered(OFFER)).toEqual([{ code: 'ta', name: 'Tamil', native: 'தமிழ்', preview: true }]);
    expect(readOffered({ languages: [{ code: 'xx' }, null, 5, { code: 'ta' }] })?.map((o) => [o.code, o.preview])).toEqual([['ta', true]]);
    expect(readOffered({ languages: [{ code: 'ta', preview: false }] })?.[0].preview).toBe(false);
    for (const bad of [null, {}, { languages: 'ta' }, []]) expect(readOffered(bad)).toBeNull();
  });
  it('with nothing chosen the start makes no request at all', async () => {
    await show(<AppText testID="word">Your cart</AppText>);
    expect((globalThis as { fetch: unknown }).fetch).not.toHaveBeenCalled();
    expect(word()).toBe('Your cart');
  });
  it.each([[404, { detail: 'Not Found' }], [200, { status: 'ok', languages: [] }], [200, 'junk']])('%s: nothing is offered', async (status, body) => {
    answer(status, body);
    await show(<Setting />);
    expect(screen.getByTestId('offered').props.children).toBe('');
  });
});

describe('choosing', () => {
  it('changes the screens at once, is kept on the phone, and goes back', async () => {
    await show(<Setting />);
    await waitFor(() => expect(screen.getByTestId('offered').props.children).toBe('ta'));
    expect(word()).toBe('Your cart');
    await fireEvent.press(screen.getByText('pick'));
    expect(word()).toBe('உங்கள் கார்ட்');
    expect(store.setItemAsync).toHaveBeenCalledWith('dawat.language', 'ta');
    await fireEvent.press(screen.getByText('english'));
    expect(word()).toBe('Your cart');
    expect(store.deleteItemAsync).toHaveBeenCalledWith('dawat.language');
  });
  it('a saved choice works offline, and returns to English when the server no longer offers it', async () => {
    (globalThis as { fetch: unknown }).fetch = jest.fn(async () => { throw new Error('offline'); });
    await inTamil(<Setting />);
    expect(word()).toBe('உங்கள் கார்ட்');
    await screen.unmount();
    answer(200, { status: 'ok', languages: [] });
    await inTamil(<Setting />);
    await waitFor(() => expect(word()).toBe('Your cart'));
  });
  it('an unknown saved code is English', async () => {
    store.getItemAsync.mockResolvedValueOnce('xx');
    await show(<AppText testID="word">Your cart</AppText>);
    expect(word()).toBe('Your cart');
    expect((globalThis as { fetch: unknown }).fetch).not.toHaveBeenCalled();
  });
});

describe('on screen in Tamil', () => {
  const card = { kind: 'order', card_id: 'c1', grand_total: 314, deliver_to: 'Madhapur', lines: [{ name: 'Idli', qty: 2, line_total: 140, is_veg: true, restaurant: 'Udupi Vihar' }] } as never;
  it('buttons, chips and tiles are translated for the eye and the screen reader', async () => {
    await inTamil(<><Button label="Place order" onPress={() => {}} /><Chip label="Veg only" selected={false} onPress={() => {}} /><Tile fill="sky" title="Your cart is empty" subtitle="Try a nearby area." onPress={() => {}} /></>);
    for (const l of ['ஆர்டர் செய்', 'சைவம் மட்டும்', 'உங்கள் கார்ட் காலியாக உள்ளது. அருகிலுள்ள பகுதியை முயற்சி செய்யுங்கள்.']) expect(screen.getByLabelText(l)).toBeTruthy();
  });
  it('the card buttons still send exactly Yes and No', async () => {
    const sent: string[] = [];
    await inTamil(<CardView card={card} cardText={null} active onAnswer={(t) => sent.push(t)} />);
    expect(screen.getByText('இந்த ஆர்டரை உறுதி செய்யலாமா?')).toBeTruthy();
    const buttons = screen.getAllByRole('button').slice(-2);
    for (const b of buttons) await fireEvent.press(b);
    expect(sent).toEqual(['Yes', 'No']);
  });
  it('a plan is still picked by its English label', async () => {
    const picked: string[] = [];
    await inTamil(<PlanOptions plans={[{ label: 'Best value', grand_total: 500, restaurants: [], budget_left: null }] as never} active onPick={(l) => picked.push(l)} />);
    await fireEvent.press(screen.getAllByRole('button')[0]);
    expect(picked).toEqual(['Best value']);
  });
  it('what a person or Dawat AI wrote is never translated', async () => {
    await inTamil(<><Bubble m={{ id: '1', role: 'user', text: 'Yes' }} /><Bubble m={{ id: '2', role: 'assistant', text: '**Total** Home' } as never} /><AppText verbatim>Home</AppText><PreviewNote name="Tamil" /></>);
    expect(screen.getByText('Yes')).toBeTruthy();
    expect(screen.getByText('Total')).toBeTruthy();
    expect(screen.getByText('Home')).toBeTruthy();
    expect(screen.getByText('Tamil is a preview: a Tamil speaker has not checked it yet.')).toBeTruthy();
  });
});

describe('Kannada', () => {
  const kn = packOf('kn')!;
  it('has the same screen texts as Tamil, so no screen is left half translated', () => {
    expect(Object.keys(kn.text)).toEqual(Object.keys(ta.text));
    for (const p of PACKS) for (const q of PACKS) if (p !== q) for (const t of Object.values(p.text)) expect(packForScript(t)?.code).not.toBe(q.code);
  });
  it('is offered next to Tamil, fills its slots, and its card buttons still send exactly Yes and No', async () => {
    expect(readOffered({ languages: [{ code: 'ta' }, { code: 'kn' }] })?.map((o) => [o.code, o.preview])).toEqual([['ta', true], ['kn', true]]);
    expect(translate('Pay ₹1234', kn)).toBe('₹1234 ಪಾವತಿಸಿ');
    expect(translate('Restaurants near HITEC City', kn)).toBe('HITEC City ಹತ್ತಿರದ ರೆಸ್ಟೋರೆಂಟ್‌ಗಳು');
    answer(200, { status: 'ok', languages: [{ code: 'kn', preview: true }] });
    store.getItemAsync.mockResolvedValueOnce('kn');
    const sent: string[] = [];
    await show(<CardView card={{ kind: 'order', card_id: 'c1', grand_total: 314, deliver_to: 'Madhapur', lines: [] } as never} cardText={null} active onAnswer={(t) => sent.push(t)} />);
    expect(screen.getByText('ಈ ಆರ್ಡರ್ ಖಚಿತಪಡಿಸಬಹುದೇ?')).toBeTruthy();
    for (const b of screen.getAllByRole('button').slice(-2)) await fireEvent.press(b);
    expect(sent).toEqual(['Yes', 'No']);
  });
});

describe('fonts', () => {
  const family = (id: string) => [screen.getByTestId(id).props.style].flat(3).find((s) => s?.fontFamily)?.fontFamily;
  it('loads two Tamil weights, once, only when Tamil text appears', async () => {
    await show(<><AppText testID="en">Hello</AppText><AppText>తెలుగు</AppText></>);
    expect(loadAsync).not.toHaveBeenCalled();
    await screen.unmount();
    await show(<><AppText testID="a">வணக்கம்</AppText><AppText testID="b" weight={700}>நன்றி</AppText><AppText testID="en">Hello</AppText></>);
    await waitFor(() => expect(family('a')).toBe('NotoSansTamil_400Regular'));
    expect(family('b')).toBe('NotoSansTamil_700Bold');
    expect(family('en')).toBe('PlusJakartaSans_400Regular');
    expect(loadAsync).toHaveBeenCalledTimes(1);
    expect(Object.keys(loadAsync.mock.calls[0][0])).toEqual(['NotoSansTamil_400Regular', 'NotoSansTamil_700Bold']);
  });
  it('Kannada text loads the two Kannada weights and no other', async () => {
    await show(<><AppText testID="a">ನಮಸ್ಕಾರ</AppText><AppText testID="b" weight={700}>ಕಾರ್ಟ್‌ನಲ್ಲಿ</AppText></>);
    await waitFor(() => expect(family('a')).toBe('NotoSansKannada_400Regular'));
    expect(family('b')).toBe('NotoSansKannada_700Bold');
    expect(loadAsync.mock.calls.map((c) => Object.keys(c[0]))).toEqual([['NotoSansKannada_400Regular', 'NotoSansKannada_700Bold']]);
  });
  it('a font that fails to load leaves the text on screen', async () => {
    loadAsync.mockRejectedValueOnce(new Error('no'));
    await show(<AppText testID="a">வணக்கம்</AppText>);
    expect(screen.getByText('வணக்கம்')).toBeTruthy();
    expect(family('a')).toBe('PlusJakartaSans_400Regular');
  });
});
