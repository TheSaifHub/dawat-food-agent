// The REAL Expo Router, with stand-in screens, proves the navigation calls payment.tsx makes leave the right back stack:
//   cart tab -> review-order -> payment -> (paid) -> order tracking, and Back from there never revisits checkout.
import { Text } from 'react-native';
import { act, fireEvent, screen } from '@testing-library/react-native';
import { renderRouter } from 'expo-router/testing-library';
import { CartBar } from '@/components/CartBar';
import { Stack, Tabs, router } from 'expo-router';

// the real CartBar reads the cart count; two dishes in the cart, so the bar shows
const mockCartValue = { cart: null, itemCount: 2 };
jest.mock('@/lib/cart', () => ({ ...jest.requireActual('@/lib/cart'), useCart: () => mockCartValue }));

const Label = ({ name }: { name: string }) => <Text testID="screen">{name}</Text>;
const screens = {
  _layout: () => <Stack screenOptions={{ headerShown: false }} />,
  // the real tabs navigator, with its screens declared as in src/app/(tabs)/_layout.tsx (Router 58 renders nothing otherwise)
  '(tabs)/_layout': () => (
    <Tabs screenOptions={{ headerShown: false }}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="cart" />
      <Tabs.Screen name="orders" />
    </Tabs>
  ),
  '(tabs)/index': () => <Label name="home" />,
  '(tabs)/orders': () => <Label name="orders" />,
  '(tabs)/cart': () => <Label name="cart" />,
  restaurants: () => <Label name="list" />,
  'restaurant/[branchId]': () => <Label name="menu" />,
  'review-order': () => <Label name="review" />,
  payment: () => <Label name="payment" />,
  'orders/[orderNo]': () => <Label name="tracking" />,
};
let view: Awaited<ReturnType<typeof renderRouter>>;
const shown = () => view.getPathname(); // the router's own idea of where we are

// What payment.tsx does on "Track" (kept identical to the screen's code; payment.test.tsx proves the screen makes these calls).
const track = (orderNo: string) => {
  router.dismissTo('/(tabs)/orders');
  router.push({ pathname: '/orders/[orderNo]', params: { orderNo } });
};

describe('the back stack around a paid order', () => {
  test('Track from the paid screen: Back from the order goes to Orders, then Home. Never review-order or payment.', async () => {
    view = await renderRouter(screens, { initialUrl: '/cart' });
    expect(shown()).toBe('/cart');
    await act(async () => router.push('/review-order'));
    await act(async () => router.push('/payment'));
    expect(shown()).toBe('/payment');

    await act(async () => track('DW1024'));
    expect(shown()).toBe('/orders/DW1024');

    const seen: string[] = [];
    for (let i = 0; i < 4 && router.canGoBack(); i++) {
      await act(async () => router.back());
      seen.push(shown());
    }
    expect(seen).not.toContain('/payment');
    expect(seen).not.toContain('/review-order');
    expect(seen[0]).toBe('/orders');
  });

  test('control: the OLD way (push the order on top of payment) does walk back through payment and the review', async () => {
    view = await renderRouter(screens, { initialUrl: '/cart' });
    await act(async () => router.push('/review-order'));
    await act(async () => router.push('/payment'));
    await act(async () => router.push({ pathname: '/orders/[orderNo]', params: { orderNo: 'DW1024' } }));
    const seen: string[] = [];
    for (let i = 0; i < 4 && router.canGoBack(); i++) {
      await act(async () => router.back());
      seen.push(shown());
    }
    expect(seen).toContain('/payment'); // this is the bug the fix removes: the test would catch a regression to this
    expect(seen).toContain('/review-order');
  });

  test('Back to Home from the paid screen lands on Home and Back from there does not reopen checkout', async () => {
    view = await renderRouter(screens, { initialUrl: '/cart' });
    await act(async () => router.push('/review-order'));
    await act(async () => router.push('/payment'));
    await act(async () => router.dismissTo('/'));
    expect(shown()).toBe('/');
    const seen: string[] = [];
    for (let i = 0; i < 3 && router.canGoBack(); i++) {
      await act(async () => router.back());
      seen.push(shown());
    }
    expect(seen).not.toContain('/payment');
    expect(seen).not.toContain('/review-order');
  });
});

// ---- the cart bar (back stack, 2026-12-02) ----
// The REAL CartBar component sits on one stand-in screen and the test presses it. It used to call router.navigate('/cart'):
// from a menu (which sits ABOVE the tabs in the stack) that pushed a SECOND tabs screen on top, so Back from Orders later walked
// down into the old menu and the restaurant list.
const withBar = (on: 'index' | 'menu') => ({
  ...screens,
  '(tabs)/index': () => (on === 'index' ? <><Label name="home" /><CartBar /></> : <Label name="home" />),
  'restaurant/[branchId]': () => (on === 'menu' ? <><Label name="menu" /><CartBar /></> : <Label name="menu" />),
});
const pressBar = async () => fireEvent.press(screen.getByLabelText('View cart, 2 items'));

/** Home -> list -> menu, then the cart bar, then the whole checkout, then Track. Returns every screen Back visits. */
async function browseOrderTrackAndGoBack(press: () => Promise<unknown>) {
  view = await renderRouter(withBar('menu'), { initialUrl: '/' });
  await act(async () => router.push('/restaurants'));
  await act(async () => router.push({ pathname: '/restaurant/[branchId]', params: { branchId: 'b1' } }));
  expect(shown()).toBe('/restaurant/b1');
  await press();
  expect(shown()).toBe('/cart');
  await act(async () => router.push('/review-order'));
  await act(async () => router.push('/payment'));
  await act(async () => track('DW1024'));
  expect(shown()).toBe('/orders/DW1024');
  const seen: string[] = [];
  for (let i = 0; i < 8 && router.canGoBack(); i++) {
    await act(async () => router.back());
    seen.push(shown());
  }
  return seen;
}

describe('the cart bar switches to the Cart tab instead of stacking another tabs screen', () => {
  test('from a menu, pressing the real cart bar lands on the Cart tab', async () => {
    view = await renderRouter(withBar('menu'), { initialUrl: '/' });
    await act(async () => router.push('/restaurants'));
    await act(async () => router.push({ pathname: '/restaurant/[branchId]', params: { branchId: 'b1' } }));
    await pressBar();
    expect(shown()).toBe('/cart');
  });
  test('after browsing, ordering and tracking, Back never reopens the menu, the list, the review or the payment', async () => {
    const seen = await browseOrderTrackAndGoBack(pressBar);
    for (const gone of ['/restaurant/b1', '/restaurants', '/review-order', '/payment']) expect(seen).not.toContain(gone);
    expect(seen[0]).toBe('/orders');
  });
  test('control: with the OLD navigate("/cart") the same journey DOES walk back into the menu and the list', async () => {
    const seen = await browseOrderTrackAndGoBack(async () => act(async () => router.navigate('/cart')));
    expect(seen).toContain('/restaurant/b1');
    expect(seen).toContain('/restaurants');
  });
  test('on a tab screen (Home) the real cart bar switches tab and adds nothing to the stack', async () => {
    view = await renderRouter(withBar('index'), { initialUrl: '/' });
    await pressBar();
    expect(shown()).toBe('/cart');
    const seen: string[] = [];
    for (let i = 0; i < 4 && router.canGoBack(); i++) {
      await act(async () => router.back());
      seen.push(shown());
    }
    expect(seen).toEqual(['/']); // one step back to the Home tab, then nothing: no second tabs screen was stacked
  });
  test('from the restaurant list (also above the tabs) the bar pops down to the tabs too', async () => {
    const list = { ...withBar('menu'), restaurants: () => <><Label name="list" /><CartBar /></>, 'restaurant/[branchId]': () => <Label name="menu" /> };
    view = await renderRouter(list, { initialUrl: '/' });
    await act(async () => router.push('/restaurants'));
    await pressBar();
    expect(shown()).toBe('/cart');
    const seen: string[] = [];
    for (let i = 0; i < 4 && router.canGoBack(); i++) {
      await act(async () => router.back());
      seen.push(shown());
    }
    expect(seen).not.toContain('/restaurants');
  });
});
