// Food photos, module (b): which picture a food item gets, and the hard rule that a veg item never gets a non-veg photo.
import { DISHES, DISH_PHOTO, FAMILY_PHOTO, ITEMS_PER_DISH, NAME_INDEX, PHOTOS } from '@/data/photoData';
import { CUISINE_DISH, cuisinePool, dishIdFor, foodVisual, normName, restaurantVisual, stableIndex, tablePhoto, type FoodVisual } from '@/lib/photos';
import { ICON_CATEGORIES, iconForCategory } from '@/lib/foodIcons';
import { contrast } from '@/theme/contrast';
import { colors } from '@/theme/tokens';

const dishes = Object.entries(DISHES);
const photoVeg = (v: FoodVisual) => (v.kind === 'photo' ? PHOTOS[v.photoId].veg : null);
const item = (id: string, over: object = {}) => ({ itemId: `r-test__${id}`, name: DISHES[id].n, isVeg: DISHES[id].v, category: DISHES[id].c, ...over });

describe('finding the dish', () => {
  test('the dish id inside the menu item id wins, even for a misleading name', () => {
    expect(dishIdFor({ itemId: 'r-udupi-n123__idli', name: 'Chicken Dum Biryani' })).toBe('idli');
  });
  test('without an item id, the name finds it; portion words in brackets are handled', () => {
    expect(dishIdFor({ name: 'Chicken Dum Biryani' })).toBe('chicken-dum-biryani');
    expect(dishIdFor({ name: 'chicken dum biryani (full)' })).toBe('chicken-dum-biryani-full');
    expect(dishIdFor({ name: 'Chicken Dum Biryani (Family Pack)' })).toBe('chicken-dum-biryani'); // unknown portion word: the dish itself
    expect(dishIdFor({ name: '  MASALA   DOSA ' })).toBe('masala-dosa');
  });
  test('Latin aliases find the dish', () => {
    const alias = Object.entries(NAME_INDEX).find(([k, d]) => d === 'chicken-dum-biryani' && k !== normName(DISHES[d].n));
    expect(alias).toBeDefined();
    expect(dishIdFor({ name: alias![0] })).toBe('chicken-dum-biryani');
  });
  test('an unknown name, or an item id with an unknown dish and an unknown name, finds nothing', () => {
    expect(dishIdFor({ name: 'Zebra Stew' })).toBeNull();
    expect(dishIdFor({ itemId: 'r1__no-such-dish', name: 'Zebra Stew' })).toBeNull();
    expect(dishIdFor({ itemId: 'no-separator', name: 'Zebra Stew' })).toBeNull();
  });
});

describe('the three tiers', () => {
  test('a dish with its own photo gets it', () => {
    const v = foodVisual(item('chicken-dum-biryani'));
    expect(v).toMatchObject({ kind: 'photo', tier: 'dish', photoId: DISH_PHOTO['chicken-dum-biryani'] });
    expect(foodVisual(item('chicken-dum-biryani-full'))).toMatchObject({ tier: 'dish', photoId: DISH_PHOTO['chicken-dum-biryani'] });
  });
  test('a dish without one gets the photo of its family, matched to veg / non-veg', () => {
    expect(foodVisual(item('plain-naan'))).toMatchObject({ kind: 'photo', tier: 'family', photoId: FAMILY_PHOTO['bread:veg'] });
    expect(foodVisual(item('mutton-dum-biryani-full'))).toMatchObject({ kind: 'photo' }); // shares the mutton dum biryani photo
    expect(foodVisual(item('egg-biryani'))).toMatchObject({ kind: 'photo' });
    const v = foodVisual(item('mushroom-biryani'));
    expect(v).toMatchObject({ kind: 'photo', tier: 'family', photoId: FAMILY_PHOTO['biryani:veg'] });
  });
  test('a dish with neither gets a category icon from its category', () => {
    const v = foodVisual(item('croissant'));
    expect(v.kind).toBe('icon');
    if (v.kind === 'icon') expect(v.icon).toEqual(iconForCategory('bakery'));
  });
  test('Soft Drink and Mineral Water use the drink icon (no photo, no brand)', () => {
    for (const id of ['soft-drink', 'mineral-water']) {
      const v = foodVisual(item(id));
      expect(v.kind).toBe('icon');
      if (v.kind === 'icon') expect(v.icon.glyph).toBe('cup-water');
    }
  });
  test('an unknown dish never gets a photo, only an icon from the category it came with', () => {
    const v = foodVisual({ name: 'Zebra Stew', isVeg: true, category: 'curry' });
    expect(v.kind).toBe('icon');
    if (v.kind === 'icon') expect(v.icon).toEqual(iconForCategory('curry'));
  });
});

describe('HARD RULE: a veg item never gets a non-veg photo', () => {
  test('the tables alone are safe: for every veg dish, its own or its family photo is a veg photo (no guard involved)', () => {
    const bad: string[] = [];
    for (const [id, d] of dishes) {
      if (!d.v) continue;
      const t = tablePhoto(id, true);
      if (t && !PHOTOS[t.photoId].veg) bad.push(`${id} -> ${t.photoId}`);
    }
    expect(bad).toEqual([]);
  });
  test('every dish photo is tagged the same veg / non-veg as its dish (two independent sources: the photo tag and the database flag)', () => {
    const bad = Object.entries(DISH_PHOTO).filter(([id, pid]) => PHOTOS[pid].veg !== DISHES[id].v);
    expect(bad).toEqual([]);
  });
  test('a non-veg dish never gets a veg family photo (a paneer photo on a meat dish is just as wrong)', () => {
    const bad = dishes.filter(([id, d]) => {
      if (d.v || DISH_PHOTO[id]) return false;
      const v = foodVisual(item(id));
      return photoVeg(v) === true;
    });
    expect(bad).toEqual([]);
  });
  test('ALL 23,784 menu items: every dish as the menu sends it (item id, name, veg flag, category)', () => {
    let items = 0;
    const bad: string[] = [];
    for (const [id, d] of dishes) {
      items += ITEMS_PER_DISH[id];
      const v = foodVisual(item(id));
      if (d.v && photoVeg(v) === false) bad.push(id);
    }
    expect(items).toBe(23784);
    expect(bad).toEqual([]);
  });
  test('the same by name only (chat cards carry no item id)', () => {
    const bad = dishes.filter(([id, d]) => d.v && photoVeg(foodVisual({ name: d.n, isVeg: true, category: d.c })) === false);
    expect(bad).toEqual([]);
  });
  test('every name and alias, whatever dish it points at', () => {
    const bad = Object.entries(NAME_INDEX).filter(([key, id]) => DISHES[id].v && photoVeg(foodVisual({ name: key, isVeg: true })) === false);
    expect(bad).toEqual([]);
  });
  test('hostile data: a non-veg dish name on an item flagged veg never shows a non-veg photo', () => {
    const bad = dishes.filter(([id, d]) => !d.v && photoVeg(foodVisual({ itemId: `r__${id}`, name: d.n, isVeg: true, category: d.c })) === false);
    expect(bad).toEqual([]);
  });
  test('hostile data: a veg dish flagged non-veg by mistake still cannot show a non-veg photo', () => {
    const bad = dishes.filter(([id, d]) => d.v && photoVeg(foodVisual({ itemId: `r__${id}`, name: d.n, isVeg: false, category: d.c })) === false);
    expect(bad).toEqual([]);
  });
  test('restaurants: a veg-only restaurant never shows a non-veg photo, for every cuisine', () => {
    const cuisines = ['Biryani', 'Hyderabadi', 'Indian', 'North Indian', 'South Indian', 'Andhra', 'Kebab & Grill', 'Chinese', 'Asian', 'Pizza', 'Burgers', 'Fried Chicken', 'Desserts', 'Tea', 'Cafe', 'Juices & Shakes', 'Sandwiches', 'Italian', 'Arabian', 'Irani Cafe', 'Breakfast', 'Bakery', 'Multi-cuisine', 'Seafood', 'Mexican', 'Continental', 'Rolls & Wraps'];
    const bad = cuisines.filter((c) => photoVeg(restaurantVisual({ cuisines: [c], vegOnly: true })) === false);
    expect(bad).toEqual([]);
    expect(photoVeg(restaurantVisual({ cuisines: ['Fried Chicken'], vegOnly: true }))).toBeNull(); // no veg version: icon, not a chicken photo
    expect(photoVeg(restaurantVisual({ cuisines: ['Biryani'], vegOnly: false }))).toBe(false); // a mixed restaurant may show a non-veg dish
  });
});

describe('HARD RULE holds even when the tables are wrong (the guard, tested by corrupting them)', () => {
  const nonVegPhoto = DISH_PHOTO['chicken-dum-biryani'];
  const vegPhoto = DISH_PHOTO['veg-dum-biryani'];
  afterEach(() => jest.restoreAllMocks());
  test('a non-veg photo in a veg FAMILY slot is refused: the item gets an icon', () => {
    jest.replaceProperty(FAMILY_PHOTO, 'bread:veg', nonVegPhoto);
    const v = foodVisual(item('plain-naan'));
    expect(v.kind).toBe('icon');
  });
  test('a non-veg photo given to a veg DISH is refused: the item gets its veg family photo, else an icon', () => {
    jest.replaceProperty(DISH_PHOTO, 'veg-dum-biryani', nonVegPhoto);
    const v = foodVisual(item('veg-dum-biryani'));
    expect(photoVeg(v)).not.toBe(false);
    expect(v).toMatchObject({ kind: 'photo', tier: 'family', photoId: FAMILY_PHOTO['biryani:veg'] });
  });
  test('a non-veg photo in both slots for a veg dish leaves only the icon', () => {
    jest.replaceProperty(DISH_PHOTO, 'veg-dum-biryani', nonVegPhoto);
    jest.replaceProperty(FAMILY_PHOTO, 'biryani:veg', nonVegPhoto);
    expect(foodVisual(item('veg-dum-biryani')).kind).toBe('icon');
  });
  test('a photo id that does not exist is never shown', () => {
    jest.replaceProperty(DISH_PHOTO, 'veg-dum-biryani', 'p999');
    jest.replaceProperty(FAMILY_PHOTO, 'biryani:veg', 'p999');
    expect(foodVisual(item('veg-dum-biryani')).kind).toBe('icon');
  });
  test('if the veg dish of a cuisine were wrongly a non-veg dish, a veg-only restaurant still cannot show non-veg (the guard)', () => {
    jest.replaceProperty(CUISINE_DISH, 'Indian', { nonveg: 'butter-chicken', veg: 'butter-chicken' });
    expect(photoVeg(restaurantVisual({ cuisines: ['Indian'], vegOnly: true }))).not.toBe(false);
  });
  test('when no dish of the cuisine has a usable photo, the card gets the cuisine icon, not the dish icon', () => {
    // module 6: the card rotates among a pool, so every dish of the pool is broken here (a lone broken one just gets skipped)
    for (const d of cuisinePool('Andhra', false)) jest.replaceProperty(DISH_PHOTO, d, 'p999');
    for (const k of Object.keys(FAMILY_PHOTO)) jest.replaceProperty(FAMILY_PHOTO, k, 'p999');
    const v = restaurantVisual({ cuisines: ['Andhra'], vegOnly: false });
    expect(v.kind).toBe('icon');
    if (v.kind === 'icon') expect(v.category).toBe('meals'); // the cuisine's category, not curry (the dish's)
  });
  test('a veg photo on a non-veg dish is allowed (the rule is one-way), and the control works', () => {
    jest.replaceProperty(DISH_PHOTO, 'chicken-dum-biryani', vegPhoto);
    expect(foodVisual(item('chicken-dum-biryani'))).toMatchObject({ kind: 'photo', photoId: vegPhoto });
  });
});

describe('restaurant cards', () => {
  test('the first cuisine with a photo wins; Multi-cuisine alone gets an icon', () => {
    expect(restaurantVisual({ cuisines: ['Multi-cuisine', 'Biryani'], vegOnly: false })).toMatchObject({ kind: 'photo', label: PHOTOS[DISH_PHOTO['chicken-dum-biryani']].label });
    const v = restaurantVisual({ cuisines: ['Multi-cuisine'], vegOnly: false });
    expect(v.kind).toBe('icon');
  });
  test('the representative dish follows the restaurant: veg-only gets the veg dish, mixed gets the non-veg one', () => {
    expect(restaurantVisual({ cuisines: ['Indian'], vegOnly: true })).toMatchObject({ kind: 'photo', tier: 'dish', photoId: DISH_PHOTO['paneer-butter-masala'] });
    expect(restaurantVisual({ cuisines: ['Indian'], vegOnly: false })).toMatchObject({ kind: 'photo', tier: 'dish', photoId: DISH_PHOTO['butter-chicken'] });
    expect(restaurantVisual({ cuisines: ['Chinese'], vegOnly: true })).toMatchObject({ photoId: DISH_PHOTO['veg-fried-rice'] });
    expect(restaurantVisual({ cuisines: ['Chinese'], vegOnly: false })).toMatchObject({ photoId: DISH_PHOTO['chicken-fried-rice'] });
  });
  test('the veg dish of every cuisine really is a vegetarian dish, and every named dish exists', () => {
    for (const [cuisine, rep] of Object.entries(CUISINE_DISH)) {
      expect([cuisine, DISHES[rep.nonveg]]).not.toContain(undefined);
      if (rep.veg) expect([cuisine, DISHES[rep.veg]?.v]).toEqual([cuisine, true]);
    }
  });
});

describe('restaurant card photos rotate among the same cuisine dishes, by restaurant id (module 6)', () => {
  const CUISINES = Object.keys(CUISINE_DISH);
  const ids = Array.from({ length: 300 }, (_, i) => `restaurant-${i}-${(i * 7919) % 1000}`);
  afterEach(() => jest.restoreAllMocks()); // the corruption test below must not leak into the others
  const pick = (cuisine: string, vegOnly: boolean, id: string | null) => restaurantVisual({ cuisines: [cuisine], vegOnly, restaurantId: id });

  test('every pool dish exists and shows a photo (own or family), and the first one is the representative dish', () => {
    for (const c of CUISINES) for (const veg of [true, false]) {
      const pool = cuisinePool(c, veg);
      const rep = veg ? CUISINE_DISH[c].veg : CUISINE_DISH[c].nonveg;
      if (!rep) { expect(pool).toEqual([]); continue; }
      expect([c, pool[0]]).toEqual([c, rep]);
      for (const d of pool) {
        expect([c, d, !!DISHES[d]]).toEqual([c, d, true]);
        const v = foodVisual({ itemId: `x__${d}`, name: DISHES[d].n, isVeg: veg ? true : DISHES[d].v, category: DISHES[d].c });
        expect([c, d, v.kind]).toEqual([c, d, 'photo']); // its own photo, or its family's: a card never ends up with an icon from a pool dish
      }
    }
  });
  test('a veg-only restaurant pool holds only vegetarian dishes, for every cuisine', () => {
    for (const c of CUISINES) for (const d of cuisinePool(c, true)) expect([c, d, DISHES[d].v]).toEqual([c, d, true]);
  });
  test('HARD RULE: a veg-only restaurant never shows a non-veg photo, for every cuisine and 300 restaurant ids', () => {
    const bad: string[] = [];
    for (const c of [...CUISINES, 'Bakery', 'Multi-cuisine', 'Seafood']) for (const id of ids) if (photoVeg(pick(c, true, id)) === false) bad.push(`${c}/${id}`);
    expect(bad).toEqual([]);
  });
  test('HARD RULE holds when a pool is corrupted with a non-veg dish: the veg guard still refuses it', () => {
    jest.replaceProperty(CUISINE_DISH, 'Indian', { nonveg: 'butter-chicken', veg: 'butter-chicken' });
    for (const id of ids.slice(0, 50)) expect(photoVeg(pick('Indian', true, id))).not.toBe(false);
  });
  test('the pick is deterministic: the same restaurant always gets the same photo', () => {
    for (const c of CUISINES) for (const id of ids.slice(0, 20)) expect(pick(c, false, id)).toEqual(pick(c, false, id));
    expect(stableIndex('restaurant-42', 7)).toBe(stableIndex('restaurant-42', 7));
    expect(stableIndex('abc', 1)).toBe(0);
    expect(stableIndex('x', 0)).toBe(0);
  });
  test('different restaurants of the same cuisine get different photos: every pool photo is used, none dominates', () => {
    for (const [c, veg, min] of [['Indian', false, 4], ['Indian', true, 4], ['South Indian', true, 4], ['Chinese', false, 4], ['Cafe', true, 3], ['Biryani', false, 3]] as const) {
      const counts = new Map<string, number>();
      for (const id of ids) {
        const v = pick(c, veg, id);
        if (v.kind === 'photo') counts.set(v.photoId, (counts.get(v.photoId) ?? 0) + 1);
      }
      expect([c, veg, counts.size >= min]).toEqual([c, veg, true]);
      expect(Math.max(...counts.values())).toBeLessThan(ids.length * 0.6); // no photo takes most cards
    }
  });
  test('two neighbours in a list: for most pairs the photo differs (not the same dosa for every card)', () => {
    let same = 0;
    for (let i = 0; i + 1 < ids.length; i++) {
      const a = pick('South Indian', true, ids[i]);
      const b = pick('South Indian', true, ids[i + 1]);
      if (a.kind === 'photo' && b.kind === 'photo' && a.photoId === b.photoId) same++;
    }
    expect(same / (ids.length - 1)).toBeLessThan(0.4); // 4 dishes in the pool: about 25% by chance
  });
  test('without a restaurant id the representative dish is shown (the old behaviour)', () => {
    expect(pick('Indian', false, null)).toMatchObject({ photoId: DISH_PHOTO['butter-chicken'] });
    expect(pick('Indian', true, undefined as unknown as null)).toMatchObject({ photoId: DISH_PHOTO['paneer-butter-masala'] });
  });
  test('a mixed restaurant may show a veg dish of its cuisine, but only dishes of that cuisine pool', () => {
    const allowed = new Set(cuisinePool('Indian', false).map((d) => DISH_PHOTO[d]));
    for (const id of ids) {
      const v = pick('Indian', false, id);
      expect(v.kind === 'photo' && allowed.has(v.photoId)).toBe(true);
    }
  });
});

describe('how much gets what (frozen so a table change is a deliberate act)', () => {
  test('share of all menu items by tier, veg, non-veg and all', () => {
    const t = { veg: { dish: 0, family: 0, icon: 0 }, nonveg: { dish: 0, family: 0, icon: 0 } };
    for (const [id, d] of dishes) {
      const v = foodVisual(item(id));
      t[d.v ? 'veg' : 'nonveg'][v.kind === 'photo' ? v.tier : 'icon'] += ITEMS_PER_DISH[id];
    }
    const pct = (n: number, of: number) => Math.round((1000 * n) / of) / 10;
    const out = (g: { dish: number; family: number; icon: number }) => {
      const tot = g.dish + g.family + g.icon;
      return [pct(g.dish, tot), pct(g.family, tot), pct(g.icon, tot)];
    };
    const all = { dish: t.veg.dish + t.nonveg.dish, family: t.veg.family + t.nonveg.family, icon: t.veg.icon + t.nonveg.icon };
    expect([t.veg, t.nonveg, all].map(out)).toEqual(EXPECTED);
  });
});

describe('category icons', () => {
  test('every menu category has its own icon, and an unknown one gets the plain default', () => {
    const cats = [...new Set(Object.values(DISHES).map((d) => d.c))];
    expect(cats).toHaveLength(26);
    for (const c of cats) expect(ICON_CATEGORIES).toContain(c);
    expect(iconForCategory('something-new').glyph).toBe('silverware-fork-knife');
    expect(iconForCategory(null).glyph).toBe('silverware-fork-knife');
  });
  test('every glyph exists in the bundled icon set', () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const glyphs = require('@expo/vector-icons/build/vendor/react-native-vector-icons/glyphmaps/MaterialCommunityIcons.json') as Record<string, number>;
    for (const c of [...ICON_CATEGORIES, 'unknown']) expect(glyphs[iconForCategory(c).glyph]).toBeDefined();
  });
  test('the icon (ink) is readable on every tile colour', () => {
    for (const c of [...ICON_CATEGORIES, 'unknown']) expect(contrast(colors.ink, colors[iconForCategory(c).fill])).toBeGreaterThanOrEqual(4.5);
  });
});

// Frozen: [veg, non-veg, all] x [dish photo %, family photo %, icon %] of items.
const EXPECTED: number[][] = [[64.9, 8.7, 26.5], [70.3, 7.4, 22.3], [66.6, 8.3, 25.2]];
