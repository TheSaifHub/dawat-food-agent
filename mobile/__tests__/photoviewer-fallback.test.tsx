// v1.1 feature 2A, the safety half: the zoom code is loaded only when a photo is opened (never at app start), and if the
// installed app cannot load or draw it, the photo still opens, fitted, with its label and Close.
//
// The zoom module is replaced for this whole file by a stand-in whose behaviour each test picks. A factory that throws is
// not cached by Jest, so a later test can choose a different behaviour without resetting the module registry (a reset
// would make React Native load second copies of React for its lazily loaded components).
import { AccessibilityInfo, Platform } from 'react-native';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { MenuItemRow, type MenuItem } from '@/components/MenuParts';
import { PHOTO_VIEWER_LABEL, PhotoViewer, loadZoom, resetZoomLoaderForTests } from '@/components/PhotoViewer';
import { PHOTO_FILES } from '@/data/photoAssets';

type Mode = 'ok' | 'throw-on-load' | 'throw-on-draw';
const state = (): { mode: Mode; loads: number } => (globalThis as any).__zoomStandIn;
(globalThis as any).__zoomStandIn = { mode: 'ok', loads: 0 };

jest.mock('@/components/ZoomablePhoto', () => {
  const React = require('react');
  const { View } = require('react-native');
  const s = (globalThis as any).__zoomStandIn;
  s.loads += 1;
  if (s.mode === 'throw-on-load') throw new Error('[Reanimated] Mismatch between JavaScript part and native part');
  if (s.mode === 'throw-on-draw')
    return {
      ZoomablePhoto: () => {
        throw new Error('draw failed');
      },
    };
  return { ZoomablePhoto: () => React.createElement(View, { testID: 'zoom-stand-in' }) };
});

const noop = () => undefined;
const item: MenuItem = {
  item_id: 'r-test__chicken-dum-biryani', name: 'Chicken Dum Biryani', price: 280, is_veg: false, spice_level: 2, serves: 1, category: 'biryani', course: 'main',
};

beforeEach(() => {
  resetZoomLoaderForTests();
  jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(false);
});
afterEach(() => jest.restoreAllMocks());

// The tests run in this order on purpose: a stand-in that throws on load is never cached by Jest, so the modes go
// throw-on-load (tests 1 to 3), then throw-on-draw (test 4, cached from then on). Platform.OS is set back after each
// test by jest.restoreAllMocks. The working zoom path is covered
// by photoviewer.test.tsx.
test('web: opening a photo never loads the zoom code at all (zoom is off on web until a real iPhone test)', async () => {
  state().mode = 'throw-on-load';
  jest.replaceProperty(Platform, 'OS', 'web');
  await render(<MenuItemRow item={item} qty={0} onAdd={noop} onMinus={noop} />);
  await act(async () => {
    await fireEvent.press(screen.getByTestId('food-photo-open'));
  });
  expect(screen.getByTestId('plain-photo')).toBeTruthy();
  expect(state().loads).toBe(0);
});

test('showing a menu with photos does not load the zoom code; the first tap on a photo tries to', async () => {
  state().mode = 'throw-on-load';
  expect(state().loads).toBe(0);
  await render(<MenuItemRow item={item} qty={0} onAdd={noop} onMinus={noop} />);
  expect(screen.getByTestId('food-photo-open')).toBeTruthy();
  expect(state().loads).toBe(0); // app start and menus never touch the gesture libraries
  await act(async () => {
    await fireEvent.press(screen.getByTestId('food-photo-open'));
  });
  expect(state().loads).toBe(1);
  expect(screen.getByTestId('plain-photo')).toBeTruthy(); // and when it cannot load, the photo still opens
});

test('the zoom code fails to load: plain photo, the label and Close still there, and no retry on every open', async () => {
  state().mode = 'throw-on-load';
  state().loads = 0;
  expect(loadZoom()).toBeNull();
  expect(loadZoom()).toBeNull();
  expect(state().loads).toBe(1); // tried once, then remembered as unavailable
  const onClose = jest.fn();
  await render(<PhotoViewer visible photoId="p001" source={PHOTO_FILES.p001} title="Double ka meetha" onClose={onClose} />);
  expect(screen.getByTestId('plain-photo')).toBeTruthy();
  expect(screen.queryByTestId('zoom-stand-in')).toBeNull();
  expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
  await act(async () => {
    await fireEvent.press(screen.getByLabelText('Close photo'));
  });
  expect(onClose).toHaveBeenCalledTimes(1);
});

test('the zoom code loads but fails while drawing: plain photo instead of a broken screen', async () => {
  jest.spyOn(console, 'error').mockImplementation(() => undefined); // React reports the caught error
  state().mode = 'throw-on-draw';
  state().loads = 0;
  const onClose = jest.fn();
  await render(<PhotoViewer visible photoId="p001" source={PHOTO_FILES.p001} title="Double ka meetha" onClose={onClose} />);
  expect(screen.getByTestId('plain-photo')).toBeTruthy();
  expect(screen.getByTestId('plain-photo').props.accessibilityLabel).toBe('Illustrative photo: Double ka meetha');
  expect(screen.getByText(PHOTO_VIEWER_LABEL)).toBeTruthy();
  expect(state().loads).toBe(1); // it really loaded this time: the fallback came from the draw failure
  await act(async () => {
    await fireEvent.press(screen.getByLabelText('Close photo'));
  });
  expect(onClose).toHaveBeenCalledTimes(1);
});
