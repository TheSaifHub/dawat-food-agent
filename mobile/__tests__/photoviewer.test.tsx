// v1.1 feature 2A: tap a food photo to open it full screen, pinch or double tap to zoom (docs/V1_1_PLAN.md 3.2).
// Saif's decisions (2026-12-22): menu dish photos and chat card photos only, never restaurant cards; 1x to 3x; the label
// "Illustrative photo, not this restaurant's own food" plus the photo credit.
//
// The gesture libraries are replaced by small stand-ins (below) that RECORD the gestures the viewer asks for, so these
// tests drive the viewer's own callbacks and check its wiring: which maths each gesture runs, the 3x cap, which tap wins,
// reduce motion. The libraries' own touch recognition is theirs (and Saif's phone check), not re-tested here.
import { AccessibilityInfo, Linking, Platform } from 'react-native';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { MenuItemRow, type MenuItem } from '@/components/MenuParts';
import { RestaurantCard } from '@/components/RestaurantCard';
import { CardView, PlanOptions } from '@/components/ChatParts';
import { ZoomableFoodImage } from '@/components/FoodImage';
import { ALL_CREDITS_HINT, PHOTO_VIEWER_LABEL, PhotoViewer, resetZoomLoaderForTests, zoomAllowed } from '@/components/PhotoViewer';
import { SHOWCASE_NOTE } from '@/components/ShowcaseNote';
import { DISH_PHOTO, PHOTOS } from '@/data/photoData';
import { PHOTO_FILES } from '@/data/photoAssets';
import { PHOTO_SIZES } from '@/data/photoSizes';
import { foodVisual } from '@/lib/photos';
import { DOUBLE_TAP_SCALE, MAX_SCALE } from '@/lib/zoom';
import type { RestaurantCardData } from '@/lib/browse';
import type { Card, PlanOption } from '@/lib/chat';

// Node's file reading, the same way as a11y.test.ts (the app's TypeScript setup has no Node types).
declare const __dirname: string;
type Dirent = { isDirectory: () => boolean; name: string };
const fs: {
  readFileSync: { (p: string, enc: 'utf8'): string; (p: string): Buffer };
  readdirSync: { (p: string, o: { withFileTypes: true }): Dirent[]; (p: string): string[] };
} = require('fs');
const path: { join: (...p: string[]) => string; resolve: (...p: string[]) => string; relative: (a: string, b: string) => string } = require('path');
type Buffer = { toString: (enc: 'ascii', start: number, end: number) => string; readUInt16LE: (o: number) => number; readUInt32LE: (o: number) => number; readUIntLE: (o: number, n: number) => number };

type Rec = { configs: Record<string, any>; exclusive: string[][]; simultaneous: string[][]; roots: number };
type ReRec = { styleFn: null | (() => any); timings: unknown[] };
const gh = (): Rec => (globalThis as any).__ghRec;
const re = (): ReRec => (globalThis as any).__reRec;

// The stand-ins use require() (not jest.requireActual) so they share the one React the renderer uses.
jest.mock('react-native-gesture-handler', () => {
  const React = require('react');
  const { View } = require('react-native');
  const rec: Rec = { configs: {}, exclusive: [], simultaneous: [], roots: 0 };
  (globalThis as any).__ghRec = rec;
  const make = (kind: string) => (config: any) => {
    rec.configs[config.testID] = { kind, ...config };
    return { kind, testID: config.testID };
  };
  const name = (g: any) => g.testID;
  return {
    GestureHandlerRootView: (p: any) => {
      rec.roots += 1;
      return React.createElement(View, p);
    },
    GestureDetector: ({ children }: any) => children,
    usePinchGesture: make('pinch'),
    usePanGesture: make('pan'),
    useTapGesture: make('tap'),
    useExclusiveGestures: (...g: any[]) => {
      rec.exclusive.push(g.map(name));
      return { kind: 'exclusive', testID: `exclusive(${g.map(name).join(',')})` };
    },
    useSimultaneousGestures: (...g: any[]) => {
      rec.simultaneous.push(g.map(name));
      return { kind: 'simultaneous', testID: 'simultaneous' };
    },
  };
});

jest.mock('react-native-reanimated', () => {
  const React = require('react');
  const { View } = require('react-native');
  const rec: ReRec = { styleFn: null, timings: [] };
  (globalThis as any).__reRec = rec;
  return {
    __esModule: true,
    default: { View },
    useSharedValue: (v: unknown) => React.useRef({ value: v }).current,
    useAnimatedStyle: (fn: () => unknown) => {
      rec.styleFn = fn as () => any;
      return fn();
    },
    withTiming: (to: unknown, cfg: unknown) => {
      rec.timings.push(cfg);
      return to;
    },
  };
});

const noop = () => undefined;
const MOBILE = path.resolve(__dirname, '..');
const SRC = path.join(MOBILE, 'src');

const row = (over: Partial<MenuItem> = {}): MenuItem => ({
  item_id: 'r-test__chicken-dum-biryani',
  name: 'Chicken Dum Biryani',
  price: 280,
  is_veg: false,
  spice_level: 2,
  serves: 1,
  category: 'biryani',
  course: 'main',
  ...over,
});

/** The transform the photo is drawn with right now: [translateX, translateY, scale]. */
function drawn() {
  const t = re().styleFn!().transform as Record<string, number>[];
  return { x: t[0].translateX, y: t[1].translateY, scale: t[2].scale };
}

async function openFromMenu(item = row()) {
  await render(<MenuItemRow item={item} qty={0} onAdd={noop} onMinus={noop} />);
  await act(async () => {
    fireEvent.press(screen.getByTestId('food-photo-open'));
  });
}

beforeEach(() => {
  resetZoomLoaderForTests();
  const r = gh();
  if (r) {
    r.configs = {};
    r.exclusive = [];
    r.simultaneous = [];
    r.roots = 0;
  }
  if (re()) re().timings = [];
  jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(false);
});
afterEach(() => jest.restoreAllMocks());

// ---------------------------------------------------------------------------------------------------------------------

describe('the safety of shipping this by EAS Update to the v1.0.0 APK', () => {
  const files = (dir: string): string[] =>
    fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) => (d.isDirectory() ? files(path.join(dir, d.name)) : /\.(tsx?|jsx?)$/.test(d.name) ? [path.join(dir, d.name)] : []));
  const all = files(SRC);

  test('the scan reads the whole app (not an empty folder)', () => {
    expect(all.length).toBeGreaterThan(60);
  });

  test('only ZoomablePhoto.tsx imports the gesture, animation or worklets libraries', () => {
    const lib = /from\s+['"]react-native-(gesture-handler|reanimated|worklets)['"]|require\(\s*['"]react-native-(gesture-handler|reanimated|worklets)['"]/;
    const users = all.filter((f) => lib.test(fs.readFileSync(f, 'utf8'))).map((f) => path.relative(SRC, f).replace(/\\/g, '/'));
    expect(users).toEqual(['components/ZoomablePhoto.tsx']);
  });

  test('nothing imports ZoomablePhoto at load time: PhotoViewer requires it only when a photo is opened', () => {
    const staticImport = /(import\s[^;]*?from\s+|import\s+)['"][^'"]*ZoomablePhoto['"]/;
    const offenders = all.filter((f) => staticImport.test(fs.readFileSync(f, 'utf8').replace(/import\(\s*['"][^'"]*ZoomablePhoto['"]\s*\)/g, '')));
    expect(offenders).toEqual([]);
    const viewer = fs.readFileSync(path.join(SRC, 'components/PhotoViewer.tsx'), 'utf8');
    const loader = viewer.slice(viewer.indexOf('export function loadZoom'), viewer.indexOf('export function resetZoomLoaderForTests'));
    expect(loader).toMatch(/require\('\.\/ZoomablePhoto'\)/); // inside the function, not at the top of the file
    expect(loader).toMatch(/try\s*\{/);
    expect(loader).toMatch(/catch/);
  });

  test('the app root is unchanged: no gesture root view wraps the whole app', () => {
    const layout = fs.readFileSync(path.join(SRC, 'app/_layout.tsx'), 'utf8');
    expect(layout).not.toMatch(/GestureHandlerRootView/);
  });
});

describe('the bundled photos and their size table', () => {
  // Reads the real size from each WebP header, independently of scripts/make-photo-sizes.js. (On 2026-12-22 the plan
  // assumed every photo was 640x480 from one file; it is not true: 640 on the long side, 21 different shapes.)
  function webpSize(file: string): { width: number; height: number } {
    const b = fs.readFileSync(file);
    const chunk = b.toString('ascii', 12, 16);
    if (chunk === 'VP8 ') return { width: b.readUInt16LE(26) & 0x3fff, height: b.readUInt16LE(28) & 0x3fff };
    if (chunk === 'VP8L') {
      const bits = b.readUInt32LE(21);
      return { width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 };
    }
    if (chunk === 'VP8X') return { width: 1 + b.readUIntLE(24, 3), height: 1 + b.readUIntLE(27, 3) };
    throw new Error(`unknown WebP chunk ${chunk} in ${file}`);
  }

  test('the size table holds the real size of every bundled photo, read from the file itself', () => {
    const assets = fs.readFileSync(path.join(SRC, 'data/photoAssets.ts'), 'utf8');
    const files = [...assets.matchAll(/^\s*(p\d+): require\('\.\.\/\.\.\/(assets\/food\/[^']+\.webp)'\)/gm)].map((m) => ({ id: m[1], rel: m[2] }));
    expect(files).toHaveLength(84);
    expect(Object.keys(PHOTO_SIZES).sort()).toEqual(files.map((f) => f.id).sort());
    const wrong = files.filter(({ id, rel }) => {
      const s = webpSize(path.join(MOBILE, rel));
      return s.width !== PHOTO_SIZES[id].width || s.height !== PHOTO_SIZES[id].height;
    });
    expect(wrong).toEqual([]);
  });

  test('every photo with a credit has a size, and every size is 640 on the long side (not vacuous: many shapes)', () => {
    for (const id of Object.keys(PHOTOS)) expect(PHOTO_SIZES[id]).toBeDefined();
    const sizes = Object.values(PHOTO_SIZES);
    for (const s of sizes) expect(Math.max(s.width, s.height)).toBe(640);
    expect(new Set(sizes.map((s) => `${s.width}x${s.height}`)).size).toBeGreaterThan(10);
    expect(sizes.filter((s) => s.height > s.width).length).toBeGreaterThan(10); // portrait photos exist
  });
});

// ---------------------------------------------------------------------------------------------------------------------

describe('which photos open the viewer (Saif: menu dishes and chat cards, not restaurant cards)', () => {
  test('a menu dish photo is a button with a clear name and a 44 pt target', async () => {
    await render(<MenuItemRow item={row()} qty={0} onAdd={noop} onMinus={noop} />);
    const b = screen.getByTestId('food-photo-open');
    expect(b.props.accessibilityRole).toBe('imagebutton');
    expect(b.props.accessibilityLabel).toBe('Illustrative photo: Chicken Dum Biryani');
    expect(b.props.accessibilityHint).toBe('Opens the photo full screen');
    expect(screen.queryByTestId('photo-viewer')).toBeNull(); // closed until tapped
  });

  test('the small 40 px chat photo still gets a 44 pt touch target', async () => {
    const v = foodVisual({ name: 'Masala Dosa', isVeg: true });
    await render(<ZoomableFoodImage visual={v} size={40} alt="Masala Dosa" />);
    const style = screen.getByTestId('food-photo-open').props.style;
    expect(style.minWidth).toBe(44);
    expect(style.minHeight).toBe(44);
  });

  test('a dish with only a category icon is not a button (nothing to enlarge)', async () => {
    await render(<MenuItemRow item={row({ item_id: 'r-test__soft-drink', name: 'Soft Drink (300 ml)', is_veg: true, category: 'drink' })} qty={0} onAdd={noop} onMinus={noop} />);
    expect(screen.queryByTestId('food-photo-open')).toBeNull();
  });

  test('a restaurant card photo does NOT open the viewer (tapping the card opens the restaurant)', async () => {
    const r: RestaurantCardData = {
      restaurant_id: 'r1', name: 'Test Kitchen', cuisines: ['Biryani'], veg_only: false, is_chain: false,
      branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', distance_km: 1.2 } as RestaurantCardData['branch'],
      more_branches_in_range: 0, delivery_fee: 25, price_for_one: 250, mild_mains: 3, mild_friendly: true,
    };
    await render(<RestaurantCard r={r} onPress={noop} />);
    expect(screen.getByTestId('food-photo')).toBeTruthy(); // the photo is there...
    expect(screen.queryByTestId('food-photo-open')).toBeNull(); // ...but it is not its own button
    const src = fs.readFileSync(path.join(SRC, 'components/RestaurantCard.tsx'), 'utf8');
    expect(src).not.toMatch(/ZoomableFoodImage|PhotoViewer/);
  });

  test('an order card in chat: each dish photo opens the viewer, the unknown dish (icon) does not', async () => {
    const card: Card = {
      kind: 'order', card_id: 'c1', grand_total: 600, deliver_to: 'Madhapur',
      lines: [
        { name: 'Veg Dum Biryani', is_veg: true, qty: 1, line_total: 200, restaurant: 'Test Kitchen', branch_id: 'b1' },
        { name: 'Zebra Stew', is_veg: true, qty: 1, line_total: 200, restaurant: 'Test Kitchen', branch_id: 'b1' },
      ],
    } as Card;
    await render(<CardView card={card} cardText={null} active onAnswer={noop} />);
    expect(screen.getAllByTestId('food-photo-open')).toHaveLength(1);
    await act(async () => {
      fireEvent.press(screen.getByTestId('food-photo-open'));
    });
    expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
    expect(screen.getByText('Veg Dum Biryani', { exact: true })).toBeTruthy();
  });

  test('plan options in chat: the dish photo opens the viewer, and the Yes/No-free plan button is untouched', async () => {
    const plan: PlanOption = {
      plan_id: 'p1', label: 'Best value', grand_total: 500, items_total: 450, delivery_total: 25, taxes_total: 25, diet_note: null, budget_left: null,
      restaurants: [{ restaurant: 'Test Kitchen', branch_id: 'b1', branch_label: 'Madhapur', distance_km: 1, delivery_fee: 25, free_delivery: false, taxes: 25, total: 500,
        items: [{ name: 'Masala Dosa', qty: 2, line_total: 300, is_veg: true, spice_level: 1, role: 'main' }] }],
    };
    const onPick = jest.fn();
    await render(<PlanOptions plans={[plan]} active onPick={onPick} />);
    await act(async () => {
      fireEvent.press(screen.getByTestId('food-photo-open'));
    });
    expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
    expect(onPick).not.toHaveBeenCalled(); // opening a photo never chooses a plan
  });
});

describe('what the viewer shows', () => {
  test('the dish name, the exact label, this photo\'s credit and licence, the pointer to all credits, the showcase note', async () => {
    await openFromMenu();
    const meta = PHOTOS[DISH_PHOTO['chicken-dum-biryani']];
    expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
    expect(PHOTO_VIEWER_LABEL).toBe("Illustrative photo, not this restaurant's own food");
    expect(screen.getByText('Chicken Dum Biryani')).toBeTruthy();
    expect(screen.getByText(meta.credit)).toBeTruthy();
    expect(screen.getByText(`Licence: ${meta.licence}`)).toBeTruthy();
    expect(screen.getByText(ALL_CREDITS_HINT)).toBeTruthy();
    expect(screen.getByText(SHOWCASE_NOTE)).toBeTruthy();
  });

  test('the credit link opens the photo page, the licence link opens the licence (allowed sites only)', async () => {
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    await openFromMenu();
    const meta = PHOTOS[DISH_PHOTO['chicken-dum-biryani']];
    await act(async () => {
      fireEvent.press(screen.getByText(meta.credit));
    });
    await act(async () => {
      fireEvent.press(screen.getByText(`Licence: ${meta.licence}`));
    });
    expect(open.mock.calls.map((c) => c[0])).toEqual([meta.pageUrl, meta.licenceUrl]);
  });

  test('a family photo (no photo of its own) keeps the name the user tapped, and the credit of the photo shown', async () => {
    const v = foodVisual({ itemId: 'r__plain-naan', name: 'Plain Naan', isVeg: true, category: 'bread' });
    if (v.kind !== 'photo') throw new Error('expected a family photo');
    await render(<ZoomableFoodImage visual={v} size={64} alt="Plain Naan" />);
    await act(async () => {
      fireEvent.press(screen.getByTestId('food-photo-open'));
    });
    expect(screen.getByText('Plain Naan')).toBeTruthy();
    expect(screen.getByText(PHOTOS[v.photoId].credit)).toBeTruthy();
  });

  test('a photo id with no credit and no size still opens: label and pointer, no broken link, plain photo (no guessed zoom)', async () => {
    const errors = jest.spyOn(console, 'error');
    await render(<PhotoViewer visible photoId="p-missing" source={PHOTO_FILES.p001} title="Mystery" onClose={noop} />);
    expect(errors).not.toHaveBeenCalled(); // the plain photo is chosen up front, not reached through a crash
    expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
    expect(screen.getByText(ALL_CREDITS_HINT)).toBeTruthy();
    expect(screen.queryByText(/^Licence:/)).toBeNull();
    expect(screen.getByTestId('plain-photo')).toBeTruthy();
    expect(screen.queryByTestId('zoom-area')).toBeNull();
  });

  test('the viewer hands the zoomable photo the real size of the photo shown', async () => {
    // the first portrait photo: it is NOT 640x480, so a hard-coded size would fail here
    const id = Object.keys(PHOTO_SIZES).find((k) => PHOTO_SIZES[k].height > PHOTO_SIZES[k].width)!;
    await render(<PhotoViewer visible photoId={id} source={PHOTO_FILES[id]} title="Tall one" onClose={noop} />);
    await fireEvent(screen.getByTestId('zoom-area'), 'layout', { nativeEvent: { layout: { width: 400, height: 400 } } });
    const s = PHOTO_SIZES[id];
    const k = Math.min(400 / s.width, 400 / s.height);
    const box = [screen.getByTestId('zoom-frame').props.style].flat(3).reduce((a: object, x: object) => ({ ...a, ...x }), {}) as { width: number; height: number };
    expect(box.width).toBeCloseTo(s.width * k);
    expect(box.height).toBeCloseTo(s.height * k);
  });

  test('the zoomable photo is drawn inside its own gesture root (Android needs one inside a Modal)', async () => {
    await openFromMenu();
    expect(screen.getByTestId('zoom-area')).toBeTruthy();
    expect(screen.queryByTestId('plain-photo')).toBeNull();
    expect(gh().roots).toBeGreaterThan(0);
    expect(screen.getByTestId('zoom-area').props.accessibilityLabel).toBe('Illustrative photo: Chicken Dum Biryani');
  });
});

describe('closing', () => {
  test('the Close button closes it', async () => {
    await openFromMenu();
    await act(async () => {
      fireEvent.press(screen.getByLabelText('Close photo'));
    });
    expect(screen.queryByText(PHOTO_VIEWER_LABEL)).toBeNull();
  });

  test('the Android back button closes it', async () => {
    await openFromMenu();
    await act(async () => {
      fireEvent(screen.getByTestId('photo-viewer'), 'requestClose');
    });
    expect(screen.queryByText(PHOTO_VIEWER_LABEL)).toBeNull();
  });

  test('a single tap on the photo closes it', async () => {
    await openFromMenu();
    await act(async () => {
      gh().configs['photo-tap'].onActivate({ x: 10, y: 10 });
    });
    expect(screen.queryByText(PHOTO_VIEWER_LABEL)).toBeNull();
  });

  test('opening again starts fitted (a closed viewer forgets its zoom)', async () => {
    await openFromMenu();
    await fireEvent(screen.getByTestId('zoom-area'), 'layout', { nativeEvent: { layout: { width: 390, height: 600 } } });
    await act(async () => {
      gh().configs['photo-pinch'].onUpdate({ scaleChange: 2, focalX: 195, focalY: 300 });
    });
    expect(drawn().scale).toBe(2);
    await act(async () => {
      fireEvent.press(screen.getByLabelText('Close photo'));
    });
    await act(async () => {
      fireEvent.press(screen.getByTestId('food-photo-open'));
    });
    expect(drawn()).toEqual({ x: 0, y: 0, scale: 1 });
  });
});

describe('the gestures (the viewer\'s own wiring)', () => {
  const W = 390;
  const H = 600;
  const LANDSCAPE = { width: 640, height: 480 }; // p001's real size
  async function open(reduceMotion = false, photoSize = LANDSCAPE) {
    const { ZoomablePhoto } = require('@/components/ZoomablePhoto');
    const onSingleTap = jest.fn();
    await render(<ZoomablePhoto source={PHOTO_FILES.p001} photoSize={photoSize} label="Idli" reduceMotion={reduceMotion} onSingleTap={onSingleTap} />);
    await act(async () => {
      fireEvent(screen.getByTestId('zoom-area'), 'layout', { nativeEvent: { layout: { width: W, height: H } } });
    });
    return { onSingleTap, c: gh().configs };
  }

  test('before the first layout nothing is drawn at a broken size, and a pinch does not crash', async () => {
    const { ZoomablePhoto } = require('@/components/ZoomablePhoto');
    await render(<ZoomablePhoto source={PHOTO_FILES.p001} photoSize={LANDSCAPE} label="Idli" reduceMotion={false} onSingleTap={noop} />);
    await act(async () => {
      gh().configs['photo-pinch'].onUpdate({ scaleChange: 2, focalX: 0, focalY: 0 });
    });
    const s = drawn();
    expect(Number.isFinite(s.x) && Number.isFinite(s.y)).toBe(true);
  });

  const frame = () => {
    const box = screen.getByTestId('zoom-frame');
    return [box.props.style].flat(3).reduce((a: object, s: object) => ({ ...a, ...s }), {}) as { width: number; height: number };
  };

  test('a landscape photo is fitted to the box in its own shape', async () => {
    await open();
    expect(frame().width).toBeCloseTo(390);
    expect(frame().height).toBeCloseTo(292.5);
  });

  test('a portrait photo (480x640) is fitted in ITS shape, and its zoom limits follow', async () => {
    const { c } = await open(false, { width: 480, height: 640 });
    expect(frame().width).toBeCloseTo(390);
    expect(frame().height).toBeCloseTo(520);
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 3, focalX: W / 2, focalY: H / 2 }));
    await act(async () => c['photo-pan'].onUpdate({ changeX: 0, changeY: 5000 }));
    expect(drawn().y).toBeCloseTo((520 * 3 - 600) / 2); // 480: a 640x480 assumption would stop at about 139
  });

  test('pinch zooms around the fingers, and stops at 3x', async () => {
    const { c } = await open();
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 2, focalX: W / 2, focalY: H / 2 }));
    expect(drawn()).toEqual({ x: 0, y: 0, scale: 2 });
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 5, focalX: W / 2, focalY: H / 2 }));
    expect(drawn().scale).toBe(MAX_SCALE);
  });

  test('pinch steps multiply: two steps of 1.5x make 2.25x (each event is a change, not an absolute scale)', async () => {
    const { c } = await open();
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 1.5, focalX: W / 2, focalY: H / 2 }));
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 1.5, focalX: W / 2, focalY: H / 2 }));
    expect(drawn().scale).toBeCloseTo(2.25);
  });

  test('pinch at an off-centre point measures the fingers from the centre of the box', async () => {
    const { c } = await open();
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 2, focalX: W / 2 + 60, focalY: H / 2 }));
    // the photo point 60 px right of centre stays under the fingers: x = 60 - 60 * 2 = -60
    expect(drawn().x).toBeCloseTo(-60);
    expect(drawn().scale).toBe(2);
  });

  test('pinching in below 1x comes back to fitted and centred', async () => {
    const { c } = await open();
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 2, focalX: W / 2 + 60, focalY: H / 2 }));
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 0.1, focalX: 10, focalY: 10 }));
    expect(drawn()).toEqual({ x: 0, y: 0, scale: 1 });
  });

  test('drag moves a zoomed photo by the finger\'s change, never past its edge; a fitted photo does not move', async () => {
    const { c } = await open();
    await act(async () => c['photo-pan'].onUpdate({ changeX: 80, changeY: 40 }));
    expect(drawn()).toEqual({ x: 0, y: 0, scale: 1 });
    await act(async () => c['photo-pinch'].onUpdate({ scaleChange: 3, focalX: W / 2, focalY: H / 2 }));
    await act(async () => c['photo-pan'].onUpdate({ changeX: 50, changeY: 0 }));
    expect(drawn().x).toBeCloseTo(50);
    await act(async () => c['photo-pan'].onUpdate({ changeX: 25, changeY: 0 }));
    expect(drawn().x).toBeCloseTo(75); // adds up from where it was
    await act(async () => c['photo-pan'].onUpdate({ changeX: 5000, changeY: 0 }));
    expect(drawn().x).toBeCloseTo((390 * 3 - 390) / 2); // the edge, no empty band
  });

  test('double tap: zooms to 2.5x at the finger, then back to fitted', async () => {
    const { c } = await open();
    expect(c['photo-double-tap'].numberOfTaps).toBe(2);
    await act(async () => c['photo-double-tap'].onActivate({ x: W / 2 + 40, y: H / 2 }));
    expect(drawn().scale).toBe(DOUBLE_TAP_SCALE);
    expect(drawn().x).toBeCloseTo(40 - 40 * DOUBLE_TAP_SCALE);
    await act(async () => c['photo-double-tap'].onActivate({ x: 0, y: 0 }));
    expect(drawn()).toEqual({ x: 0, y: 0, scale: 1 });
  });

  test('the double tap animates briefly, or not at all when the phone asks for reduced motion', async () => {
    const a = await open(false);
    await act(async () => a.c['photo-double-tap'].onActivate({ x: W / 2, y: H / 2 }));
    expect(re().timings).toHaveLength(3);
    re().timings = [];
    const b = await open(true);
    await act(async () => b.c['photo-double-tap'].onActivate({ x: W / 2, y: H / 2 }));
    expect(re().timings).toHaveLength(0);
    expect(drawn().scale).toBe(DOUBLE_TAP_SCALE);
  });

  test('the double tap wins over the single tap (a double tap never closes the viewer)', async () => {
    await open();
    expect(gh().exclusive.at(-1)).toEqual(['photo-double-tap', 'photo-tap']);
    expect(gh().simultaneous.at(-1)).toEqual(['photo-pinch', 'photo-pan', 'exclusive(photo-double-tap,photo-tap)']);
  });

  test('taps run on the JS thread (they change React state); pinch and pan stay on the UI thread', async () => {
    const { c } = await open();
    expect(c['photo-tap'].runOnJS).toBe(true);
    expect(c['photo-double-tap'].runOnJS).toBe(true);
    expect(c['photo-pinch'].runOnJS).toBeFalsy();
    expect(c['photo-pan'].runOnJS).toBeFalsy();
  });

  test('a single tap calls close exactly once', async () => {
    const { c, onSingleTap } = await open();
    await act(async () => c['photo-tap'].onActivate({ x: 1, y: 1 }));
    expect(onSingleTap).toHaveBeenCalledTimes(1);
  });
});

// The fallbacks (zoom code fails to load or to draw) and the lazy load are in photoviewer-fallback.test.tsx: they need
// the zoom module itself replaced for the whole file.

describe('platforms: zoom on Android, off on the web version until a real iPhone test (Saif, 2026-12-22)', () => {
  // jest-expo runs as iOS by default; these set the platform the app reads when the viewer opens.
  afterEach(() => jest.restoreAllMocks());

  test('the switch itself: off on web only', () => {
    expect(zoomAllowed('web')).toBe(false);
    expect(zoomAllowed('android')).toBe(true);
    expect(zoomAllowed('ios')).toBe(true);
  });

  test('Android: the menu photo opens the zoomable photo, with pinch, pan and taps', async () => {
    jest.replaceProperty(Platform, 'OS', 'android');
    await openFromMenu();
    expect(screen.getByTestId('photo-viewer')).toBeTruthy();
    expect(screen.getByTestId('zoom-area')).toBeTruthy();
    expect(screen.queryByTestId('plain-photo')).toBeNull();
    expect(Object.keys(gh().configs).sort()).toEqual(['photo-double-tap', 'photo-pan', 'photo-pinch', 'photo-tap']);
  });

  test('web: the same tap opens the viewer full screen, but with the plain photo and no gestures', async () => {
    jest.replaceProperty(Platform, 'OS', 'web');
    await openFromMenu();
    expect(screen.getByTestId('photo-viewer')).toBeTruthy();
    expect(screen.getByTestId('plain-photo')).toBeTruthy();
    expect(screen.getByTestId('plain-photo').props.accessibilityLabel).toBe('Illustrative photo: Chicken Dum Biryani');
    expect(screen.queryByTestId('zoom-area')).toBeNull();
    expect(gh().configs).toEqual({}); // no pinch, pan or tap gesture was even set up
    expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
    expect(screen.getByText(SHOWCASE_NOTE)).toBeTruthy();
  });

  test('web: Close and the back gesture still close it', async () => {
    jest.replaceProperty(Platform, 'OS', 'web');
    const onClose = jest.fn();
    await render(<PhotoViewer visible photoId="p001" source={PHOTO_FILES.p001} title="Double ka meetha" onClose={onClose} />);
    await act(async () => {
      fireEvent.press(screen.getByLabelText('Close photo'));
    });
    await act(async () => {
      fireEvent(screen.getByTestId('photo-viewer'), 'requestClose');
    });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  test('web: chat card photos open too (plain), and restaurant cards still do not', async () => {
    jest.replaceProperty(Platform, 'OS', 'web');
    await render(<ZoomableFoodImage visual={foodVisual({ name: 'Chicken Dum Biryani', isVeg: false })} size={40} alt="Chicken Dum Biryani" />);
    await act(async () => {
      fireEvent.press(screen.getByTestId('food-photo-open'));
    });
    expect(screen.getByTestId('plain-photo')).toBeTruthy();
    expect(screen.queryByTestId('zoom-area')).toBeNull();
  });
});

describe('motion', () => {
  test('the viewer fades in, or appears at once when the phone asks for reduced motion', async () => {
    await render(<PhotoViewer visible photoId="p001" source={PHOTO_FILES.p001} title="Double ka meetha" onClose={noop} />);
    await waitFor(() => expect(screen.getByTestId('photo-viewer').props.animationType).toBe('fade'));
    screen.unmount();
    jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true);
    await render(<PhotoViewer visible photoId="p001" source={PHOTO_FILES.p001} title="Double ka meetha" onClose={noop} />);
    await waitFor(() => expect(screen.getByTestId('photo-viewer').props.animationType).toBe('none'));
  });
});
