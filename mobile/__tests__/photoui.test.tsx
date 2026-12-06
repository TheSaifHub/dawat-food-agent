// Food photos, module (c): photos on menu rows, restaurant cards and the chat plan / order cards.
import { View } from 'react-native';
import { render, screen, within } from '@testing-library/react-native';
import { MenuItemRow, type MenuItem } from '@/components/MenuParts';
import { RestaurantCard } from '@/components/RestaurantCard';
import { CardView, PlanOptions } from '@/components/ChatParts';
import { FoodImage } from '@/components/FoodImage';
import { cuisinePool, foodVisual, restaurantVisual } from '@/lib/photos';
import { DISHES, DISH_PHOTO, FAMILY_PHOTO, PHOTOS } from '@/data/photoData';
import { PHOTO_FILES } from '@/data/photoAssets';
import type { RestaurantCardData } from '@/lib/browse';
import type { Card, PlanOption } from '@/lib/chat';

const noop = () => undefined;
const HIDDEN = { includeHiddenElements: true }; // the icon tiles are hidden from screen readers on purpose
const photoIdOf = (source: unknown): string | undefined => Object.keys(PHOTO_FILES).find((id) => PHOTO_FILES[id] === source);

const row = (id: string, over: Partial<MenuItem> = {}): MenuItem => ({
  item_id: `r-test__${id}`,
  name: DISHES[id].n,
  price: 250,
  is_veg: DISHES[id].v,
  spice_level: 1,
  serves: 1,
  category: DISHES[id].c,
  course: 'main',
  ...over,
});
const renderRow = (item: MenuItem) => render(<MenuItemRow item={item} qty={0} onAdd={noop} onMinus={noop} />);

describe('assets in the test environment', () => {
  test('each bundled photo resolves to its own, distinguishable source (so the tests below can tell photos apart)', () => {
    const sources = Object.values(PHOTO_FILES);
    expect(new Set(sources).size).toBe(sources.length);
  });
});

describe('menu rows', () => {
  test('a dish with a photo shows it, announced as an illustrative photo (no caption on the row itself)', async () => {
    await renderRow(row('chicken-dum-biryani'));
    const img = screen.getByTestId('food-photo');
    expect(img.props.accessibilityLabel).toBe('Illustrative photo: Chicken Dum Biryani');
    expect(photoIdOf(img.props.source)).toBe(DISH_PHOTO['chicken-dum-biryani']);
    expect(screen.queryByText(/illustrative/i)).toBeNull(); // the menu screen carries one note at the top, not one per row
  });
  test('a dish with no photo shows a category icon, hidden from screen readers', async () => {
    await renderRow(row('soft-drink'));
    expect(screen.queryByTestId('food-photo')).toBeNull();
    expect(screen.getByTestId('food-icon', HIDDEN).props.accessibilityElementsHidden).toBe(true);
    expect(screen.queryByText('Illustrative photo')).toBeNull();
  });
  test('the icon tile follows the menu category the row came with (curry = butter, drink = sky)', async () => {
    await renderRow({ ...row('chicken-dum-biryani'), item_id: 'r-test__zebra-stew', name: 'Zebra Stew', category: 'curry' });
    expect(screen.getByTestId('food-icon', HIDDEN).props.style.backgroundColor).toBe('#F7D78C');
  });
  test('the icon tile for a drink row is sky', async () => {
    await renderRow({ ...row('chicken-dum-biryani'), item_id: 'r-test__zebra-juice', name: 'Zebra Juice', category: 'drink' });
    expect(screen.getByTestId('food-icon', HIDDEN).props.style.backgroundColor).toBe('#A6D3F2');
  });
  test('the price, veg mark, spice and Add button are all still there', async () => {
    await renderRow(row('chicken-dum-biryani', { price: 280 }));
    expect(screen.getByText('₹280')).toBeTruthy();
    expect(screen.getByLabelText('Non-vegetarian')).toBeTruthy();
    expect(screen.getByLabelText('Add Chicken Dum Biryani')).toBeTruthy();
  });
  test('a veg item that carries a non-veg dish name still never shows a non-veg photo', async () => {
    await renderRow(row('chicken-dum-biryani', { is_veg: true }));
    const id = photoIdOf(screen.queryByTestId('food-photo')?.props.source);
    if (id) expect(PHOTOS[id].veg).toBe(true);
  });
  test('EVERY dish as a menu row: no veg row ever shows a non-veg photo (319 dishes, the whole menu)', async () => {
    const ids = Object.keys(DISHES);
    await render(
      <View>
        {ids.map((id) => (
          <View key={id} testID={`row-${id}`}>
            <MenuItemRow item={row(id)} qty={0} onAdd={noop} onMinus={noop} />
          </View>
        ))}
      </View>,
    );
    const bad: string[] = [];
    let photos = 0;
    for (const id of ids) {
      const img = within(screen.getByTestId(`row-${id}`)).queryByTestId('food-photo');
      if (!img) continue;
      photos += 1;
      const pid = photoIdOf(img.props.source);
      if (!pid) bad.push(`${id}: unknown source`);
      else if (DISHES[id].v && !PHOTOS[pid].veg) bad.push(`${id} -> ${pid}`);
    }
    expect(bad).toEqual([]);
    expect(photos).toBe(154); // 154 of the 319 dishes get a photo (own or family); the rest get icons. Not vacuous.
  });
});

const restaurantVisualPhoto = (id: string) => {
  const v = restaurantVisual({ cuisines: ['South Indian'], vegOnly: true, restaurantId: id });
  return v.kind === 'photo' ? v.source : undefined;
};
const poolPhotos = (cuisine: string, vegOnly: boolean) => cuisinePool(cuisine, vegOnly).map((d) => DISH_PHOTO[d]);
const card = (over: Partial<RestaurantCardData> = {}): RestaurantCardData => ({
  restaurant_id: 'r1',
  name: 'Test Kitchen',
  cuisines: ['Biryani'],
  veg_only: false,
  is_chain: false,
  branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', distance_km: 1.2 } as RestaurantCardData['branch'],
  more_branches_in_range: 0,
  delivery_fee: 25,
  price_for_one: 250,
  mild_mains: 3,
  mild_friendly: true,
  ...over,
});

describe('restaurant cards', () => {
  test('a biryani restaurant shows a biryani photo with the label; the card text is unchanged', async () => {
    await render(<RestaurantCard r={card()} onPress={noop} />);
    // the card rotates among the cuisine's own dishes by restaurant id (module 6): any biryani-pool photo is right
    expect(poolPhotos('Biryani', false)).toContain(photoIdOf(screen.getByTestId('food-photo').props.source));
    expect(screen.getByText('Illustrative photo')).toBeTruthy();
    expect(screen.getByText('Test Kitchen')).toBeTruthy();
    expect(screen.getByLabelText(/Test Kitchen\. Biryani\. Madhapur.*Open menu/)).toBeTruthy();
  });
  test('a veg-only restaurant shows a veg photo', async () => {
    await render(<RestaurantCard r={card({ cuisines: ['Indian'], veg_only: true })} onPress={noop} />);
    const id = photoIdOf(screen.getByTestId('food-photo').props.source);
    expect(poolPhotos('Indian', true)).toContain(id);
    expect(PHOTOS[id!].veg).toBe(true);
  });
  test('a veg-only restaurant with only a non-veg cuisine photo gets an icon, never a chicken photo', async () => {
    await render(<RestaurantCard r={card({ cuisines: ['Fried Chicken'], veg_only: true })} onPress={noop} />);
    expect(screen.queryByTestId('food-photo')).toBeNull();
    expect(screen.getByTestId('food-icon', HIDDEN)).toBeTruthy();
    expect(screen.queryByText('Illustrative photo')).toBeNull();
  });
  test('the card passes its restaurant id: cards of one cuisine do not all show the same photo, and a card keeps its photo', async () => {
    const ids = Array.from({ length: 24 }, (_, i) => `rest-${i}`);
    await render(
      <View>
        {ids.map((id) => (
          <RestaurantCard key={id} r={card({ restaurant_id: id, cuisines: ['South Indian'], veg_only: true })} onPress={noop} />
        ))}
      </View>,
    );
    const shown = screen.getAllByTestId('food-photo').map((n) => photoIdOf(n.props.source));
    expect(shown).toHaveLength(24);
    expect(new Set(shown).size).toBeGreaterThanOrEqual(3); // rotated, not one photo repeated
    for (const id of shown) expect(PHOTOS[id!].veg).toBe(true);
    // the same restaurant id always shows the same photo
    expect(shown[5]).toBe(photoIdOf(restaurantVisualPhoto('rest-5')));
  });
  test('Multi-cuisine gets an icon', async () => {
    await render(<RestaurantCard r={card({ cuisines: ['Multi-cuisine'] })} onPress={noop} />);
    expect(screen.getByTestId('food-icon', HIDDEN)).toBeTruthy();
  });
});

const orderCard = (lines: { name: string; is_veg: boolean | null }[]): Card => ({
  kind: 'order',
  card_id: 'c1',
  grand_total: 600,
  deliver_to: 'Madhapur',
  lines: lines.map((l) => ({ ...l, qty: 1, line_total: 200, restaurant: 'Test Kitchen', branch_id: 'b1' })),
});

describe('chat cards', () => {
  test('an order card shows a photo per known dish, an icon for an unknown one, and one label', async () => {
    await render(<CardView card={orderCard([{ name: 'Veg Dum Biryani', is_veg: true }, { name: 'Paneer Butter Masala', is_veg: true }, { name: 'Zebra Stew', is_veg: true }])} cardText={null} active onAnswer={noop} />);
    expect(screen.getAllByTestId('food-photo')).toHaveLength(2);
    expect(screen.getAllByTestId('food-icon', HIDDEN)).toHaveLength(1);
    expect(screen.getByText('Illustrative photos')).toBeTruthy();
  });
  test('one photo gets the singular label', async () => {
    await render(<CardView card={orderCard([{ name: 'Veg Dum Biryani', is_veg: true }])} cardText={null} active onAnswer={noop} />);
    expect(screen.getByText('Illustrative photo')).toBeTruthy();
  });
  test('veg lines never get non-veg photos; a line with an unknown veg flag does not break the card', async () => {
    await render(<CardView card={orderCard([{ name: 'Chicken Dum Biryani', is_veg: true }, { name: 'Butter Chicken', is_veg: null }])} cardText={null} active onAnswer={noop} />);
    const photos = screen.getAllByTestId('food-photo').map((p) => photoIdOf(p.props.source)!);
    expect(photos).toHaveLength(2);
    expect(PHOTOS[photos[0]].veg).toBe(true); // the veg-flagged line
  });
  test('the totals, Yes and No are untouched', async () => {
    await render(<CardView card={orderCard([{ name: 'Veg Dum Biryani', is_veg: true }])} cardText={null} active onAnswer={noop} />);
    expect(screen.getByText(/Total ₹600/)).toBeTruthy();
    expect(screen.getByLabelText(/^Yes\./)).toBeTruthy();
    expect(screen.getByLabelText(/^No\./)).toBeTruthy();
  });
  const planWith = (items: PlanOption['restaurants'][0]['items']): PlanOption => ({
      plan_id: 'p1', label: 'Best value', grand_total: 500, items_total: 450, delivery_total: 25, taxes_total: 25, diet_note: null, budget_left: null,
      restaurants: [{ restaurant: 'Test Kitchen', branch_id: 'b1', branch_label: 'Madhapur', distance_km: 1, delivery_fee: 25, free_delivery: false, taxes: 25, total: 500, items }],
    });
  test('plan options: a veg-flagged item with a non-veg dish name never shows a non-veg photo', async () => {
    await render(<PlanOptions plans={[planWith([{ name: 'Chicken Dum Biryani', qty: 1, line_total: 300, is_veg: true, spice_level: 1, role: 'main' }])]} active onPick={noop} />);
    const id = photoIdOf(screen.queryByTestId('food-photo')?.props.source);
    if (id) expect(PHOTOS[id].veg).toBe(true);
    expect(screen.getByLabelText('Vegetarian')).toBeTruthy();
  });
  test('plan options show the diet note on the card, word for word (the chat text no longer repeats it, D-089)', async () => {
    const note = '2 main portions for 2; 1 veg for 1 vegetarian; spicy (spice 2–3) for everyone, as asked.';
    await render(<PlanOptions plans={[{ ...planWith([{ name: 'Masala Dosa', qty: 1, line_total: 300, is_veg: true, spice_level: 1, role: 'main' }]), diet_note: note }]} active onPick={noop} />);
    expect(screen.getByText(note)).toBeTruthy();
  });
  test('a plan without a diet note shows no empty note line', async () => {
    await render(<PlanOptions plans={[planWith([{ name: 'Masala Dosa', qty: 1, line_total: 300, is_veg: true, spice_level: 1, role: 'main' }])]} active onPick={noop} />);
    expect(screen.queryByText(/main portions/)).toBeNull();
  });
  test('plan options show photos for their items and the label', async () => {
    const plan: PlanOption = {
      plan_id: 'p1',
      label: 'Best value',
      grand_total: 500,
      items_total: 450,
      delivery_total: 25,
      taxes_total: 25,
      diet_note: null,
      budget_left: null,
      restaurants: [
        {
          restaurant: 'Test Kitchen',
          branch_id: 'b1',
          branch_label: 'Madhapur',
          distance_km: 1,
          delivery_fee: 25,
          free_delivery: false,
          taxes: 25,
          total: 500,
          items: [{ name: 'Masala Dosa', qty: 2, line_total: 300, is_veg: true, spice_level: 1, role: 'main' }],
        },
      ],
    };
    await render(<PlanOptions plans={[plan]} active onPick={noop} />);
    expect(photoIdOf(screen.getByTestId('food-photo').props.source)).toBe(DISH_PHOTO['masala-dosa']);
    expect(screen.getByText('Illustrative photos')).toBeTruthy();
    expect(screen.getByLabelText('Vegetarian')).toBeTruthy();
  });
});

describe('FoodImage on its own', () => {
  test('an icon tile is decoration: hidden from accessibility, in the palette', async () => {
    const v = foodVisual({ name: 'Soft Drink (300 ml)', isVeg: true, category: 'drink' });
    await render(<FoodImage visual={v} size={64} alt="Soft Drink" />);
    const tile = screen.getByTestId('food-icon', HIDDEN);
    expect(tile.props.importantForAccessibility).toBe('no-hide-descendants');
    expect(tile.props.style.backgroundColor).toBe('#A6D3F2'); // sky
  });
  test('a family-fallback photo is labelled with the name the user sees, not the photo\'s own label', async () => {
    const v = foodVisual({ itemId: 'r__plain-naan', name: 'Plain Naan', isVeg: true, category: 'bread' });
    expect(v).toMatchObject({ kind: 'photo', tier: 'family', photoId: FAMILY_PHOTO['bread:veg'] });
    await render(<FoodImage visual={v} size={64} alt="Plain Naan" />);
    expect(screen.getByLabelText('Illustrative photo: Plain Naan')).toBeTruthy();
  });
});
