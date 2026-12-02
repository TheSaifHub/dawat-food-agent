import { DISHES, DISH_PHOTO, FAMILY_OF, FAMILY_PHOTO, NAME_INDEX, PHOTOS } from '@/data/photoData';
import { PHOTO_FILES } from '@/data/photoAssets';
import { iconForCategory, type FoodIcon } from './foodIcons';

/**
 * Which picture a food item gets. Code decides, the model is not involved:
 *   1. the dish's own photo (found by the dish id inside the menu item id, else by name or alias),
 *   2. else a photo of the same kind of dish (the "family"), matched to veg / non-veg,
 *   3. else a category icon.
 * HARD RULE: a vegetarian item never gets a non-vegetarian photo. It is enforced here as its own last step, on top of
 * tables that are tested to be safe by themselves, so a wrong table row or a wrong flag still cannot put meat on a veg item.
 */
export type FoodVisual =
  | { kind: 'photo'; tier: 'dish' | 'family'; photoId: string; source: number; label: string }
  | { kind: 'icon'; category: string; icon: FoodIcon };

export type FoodInput = {
  /** The menu item id, `<restaurant id>__<dish id>` (the dish id is exact when present). */
  itemId?: string | null;
  name: string;
  /** The item's own veg flag (from the menu, the cart or a chat card). null/undefined = not known. */
  isVeg?: boolean | null;
  /** The menu category (biryani, curry, ...), used only for the icon. */
  category?: string | null;
};

export function normName(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
}
const stripParens = (s: string) => s.replace(/\(.*?\)/g, ' ');

/** The dish a menu item is, or null. The id inside the item id wins; otherwise the (normalised) name or a Latin alias. */
export function dishIdFor(input: Pick<FoodInput, 'itemId' | 'name'>): string | null {
  const id = input.itemId;
  if (id) {
    const at = id.lastIndexOf('__');
    if (at >= 0 && DISHES[id.slice(at + 2)]) return id.slice(at + 2);
  }
  return NAME_INDEX[normName(input.name)] ?? NAME_INDEX[normName(stripParens(input.name))] ?? null;
}

/** The table lookup alone: the dish's own photo, else its family photo for that veg flag. No safety check (tests use this). */
export function tablePhoto(dishId: string, isVeg: boolean): { photoId: string; tier: 'dish' | 'family' } | null {
  const own = DISH_PHOTO[dishId];
  if (own) return { photoId: own, tier: 'dish' };
  const fam = FAMILY_OF[dishId];
  const famPhoto = fam ? FAMILY_PHOTO[`${fam}:${isVeg ? 'veg' : 'nonveg'}`] : undefined;
  return famPhoto ? { photoId: famPhoto, tier: 'family' } : null;
}

/** The veg promise: may this photo be shown for an item that is (or whose dish is) vegetarian? */
function safe(photoId: string, veg: boolean): boolean {
  const p = PHOTOS[photoId];
  return !!p && (!veg || p.veg);
}

export function foodVisual(input: FoodInput): FoodVisual {
  const dishId = dishIdFor(input);
  const dish = dishId ? DISHES[dishId] : null;
  const icon = (): FoodVisual => {
    const category = input.category ?? dish?.c ?? '';
    return { kind: 'icon', category, icon: iconForCategory(category) };
  };
  if (!dishId || !dish) return icon(); // an unknown dish never gets a photo
  // Strict: vegetarian if either the item or the dish says so. That one flag picks the family photo and guards every photo.
  const veg = input.isVeg === true || dish.v;
  const own = DISH_PHOTO[dishId];
  if (own && safe(own, veg)) return { kind: 'photo', tier: 'dish', photoId: own, source: PHOTO_FILES[own], label: PHOTOS[own].label };
  const fam = FAMILY_OF[dishId];
  const famPhoto = fam ? FAMILY_PHOTO[`${fam}:${veg ? 'veg' : 'nonveg'}`] : undefined;
  if (famPhoto && safe(famPhoto, veg)) return { kind: 'photo', tier: 'family', photoId: famPhoto, source: PHOTO_FILES[famPhoto], label: PHOTOS[famPhoto].label };
  return icon();
}

// ---- restaurant cards: a representative dish per cuisine (the card shows no dish, so the cuisine picks one) ----
export const CUISINE_DISH: Record<string, { nonveg: string; veg: string | null }> = {
  Biryani: { nonveg: 'chicken-dum-biryani', veg: 'veg-dum-biryani' },
  Hyderabadi: { nonveg: 'chicken-dum-biryani', veg: 'veg-dum-biryani' },
  Indian: { nonveg: 'butter-chicken', veg: 'paneer-butter-masala' },
  'North Indian': { nonveg: 'butter-chicken', veg: 'paneer-butter-masala' },
  'South Indian': { nonveg: 'masala-dosa', veg: 'masala-dosa' },
  Andhra: { nonveg: 'chicken-curry', veg: 'dal-tadka' },
  'Kebab & Grill': { nonveg: 'tandoori-chicken-half', veg: 'paneer-tikka' },
  Chinese: { nonveg: 'chicken-fried-rice', veg: 'veg-fried-rice' },
  Asian: { nonveg: 'chicken-fried-rice', veg: 'veg-fried-rice' },
  Pizza: { nonveg: 'margherita-pizza', veg: 'margherita-pizza' },
  Burgers: { nonveg: 'chicken-burger', veg: 'veg-burger' },
  'Fried Chicken': { nonveg: 'chicken-wings', veg: null },
  Desserts: { nonveg: 'gulab-jamun', veg: 'gulab-jamun' },
  Tea: { nonveg: 'masala-chai', veg: 'masala-chai' },
  Cafe: { nonveg: 'cappuccino', veg: 'cappuccino' },
  'Juices & Shakes': { nonveg: 'mango-lassi', veg: 'mango-lassi' },
  Sandwiches: { nonveg: 'chicken-sandwich', veg: 'veg-grilled-sandwich' },
  Italian: { nonveg: 'margherita-pizza', veg: 'margherita-pizza' },
  Arabian: { nonveg: 'chicken-shawarma-roll', veg: null },
  'Irani Cafe': { nonveg: 'irani-chai', veg: 'irani-chai' },
  Breakfast: { nonveg: 'idli', veg: 'idli' },
};
const CUISINE_CATEGORY: Record<string, string> = {
  Biryani: 'biryani', Hyderabadi: 'biryani', Indian: 'curry', 'North Indian': 'curry', 'South Indian': 'tiffin', Andhra: 'meals', 'Kebab & Grill': 'kebab',
  Chinese: 'noodles', Asian: 'noodles', Pizza: 'pizza', Burgers: 'burger', 'Fried Chicken': 'fried_chicken', Desserts: 'dessert', Tea: 'drink', Cafe: 'drink',
  'Juices & Shakes': 'drink', Sandwiches: 'sandwich', Italian: 'pasta', Arabian: 'shawarma', Bakery: 'bakery', Continental: 'continental', Mexican: 'mexican',
  Seafood: 'starter', 'Irani Cafe': 'drink', Breakfast: 'breakfast', 'Rolls & Wraps': 'roll', 'Multi-cuisine': 'meals',
};

/**
 * More dishes of the same cuisine, so neighbouring restaurants do not all show the same picture. The representative dish
 * (CUISINE_DISH) is always first; these follow. Every dish is a real dish with its own photo (a test checks it), and a
 * veg-only restaurant's list holds only vegetarian dishes (checked too, and the veg guard still runs on every candidate).
 */
const BIRYANI = { nonveg: ['mutton-dum-biryani', 'egg-biryani'], veg: ['bagara-rice'] };
const NORTH = { nonveg: ['kadai-chicken', 'chicken-curry', 'dal-makhani', 'butter-naan'], veg: ['kadai-paneer', 'dal-makhani', 'chana-masala', 'aloo-gobi'] };
const TIFFIN = { nonveg: ['idli', 'plain-dosa', 'medu-vada', 'pongal'], veg: ['idli', 'plain-dosa', 'medu-vada', 'pongal'] };
const CHINESE = { nonveg: ['chicken-hakka-noodles', 'egg-fried-rice', 'chicken-65', 'chicken-manchow-soup'], veg: ['veg-hakka-noodles', 'gobi-manchurian', 'veg-manchurian', 'veg-spring-roll'] };
const SWEETS = { nonveg: ['kulfi', 'double-ka-meetha', 'qubani-ka-meetha'], veg: ['kulfi', 'double-ka-meetha', 'qubani-ka-meetha'] };
const POOL_EXTRA: Record<string, { nonveg: string[]; veg: string[] }> = {
  Biryani: BIRYANI,
  Hyderabadi: BIRYANI,
  Indian: NORTH,
  'North Indian': NORTH,
  'South Indian': TIFFIN,
  Breakfast: { nonveg: ['masala-dosa', 'poori', 'upma', 'pongal'], veg: ['masala-dosa', 'poori', 'upma', 'pongal'] },
  Andhra: { nonveg: ['egg-curry', 'bagara-rice', 'mirchi-ka-salan'], veg: ['mirchi-ka-salan', 'curd-rice', 'bagara-rice'] },
  'Kebab & Grill': { nonveg: ['chicken-tikka', 'chicken-seekh-kebab', 'tandoori-chicken-full'], veg: [] },
  Chinese: CHINESE,
  Asian: CHINESE,
  Italian: { nonveg: ['penne-arrabbiata'], veg: ['penne-arrabbiata'] },
  Burgers: { nonveg: ['crispy-chicken-burger', 'veg-burger'], veg: [] },
  'Fried Chicken': { nonveg: ['chicken-lollipop'], veg: [] },
  Desserts: SWEETS,
  Tea: { nonveg: ['iced-tea'], veg: ['iced-tea'] },
  'Irani Cafe': { nonveg: ['masala-chai'], veg: ['masala-chai'] },
  Cafe: { nonveg: ['americano', 'cold-coffee', 'hot-chocolate'], veg: ['americano', 'cold-coffee', 'hot-chocolate'] },
  'Juices & Shakes': { nonveg: ['masala-chaas', 'iced-tea'], veg: ['masala-chaas', 'iced-tea'] },
  Sandwiches: { nonveg: ['veg-grilled-sandwich'], veg: [] },
  Arabian: { nonveg: ['tandoori-chicken-half', 'chicken-tikka'], veg: [] },
};

/** The dishes a card of this cuisine may show: the representative first, then its same-cuisine companions. */
export function cuisinePool(cuisine: string, vegOnly: boolean): string[] {
  const rep = CUISINE_DISH[cuisine];
  const first = rep ? (vegOnly ? rep.veg : rep.nonveg) : null;
  if (!first) return [];
  return [...new Set([first, ...(POOL_EXTRA[cuisine]?.[vegOnly ? 'veg' : 'nonveg'] ?? [])])];
}

/** A stable number in [0, n) for a key (FNV-1a): the same restaurant always gets the same pick, on every device and run. */
export function stableIndex(key: string, n: number): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < key.length; i++) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return n > 0 ? h % n : 0;
}

/**
 * The picture for a restaurant card. A vegetarian-only restaurant is matched as veg, so it can never show a non-veg photo.
 * With a restaurant id the pick rotates, by that id, among the cuisine's dishes; without one it is the representative dish.
 */
export function restaurantVisual(input: { cuisines: string[]; vegOnly: boolean; restaurantId?: string | null }): FoodVisual {
  for (const c of input.cuisines) {
    const candidates: FoodVisual[] = [];
    for (const dishId of cuisinePool(c, input.vegOnly)) {
      const dish = DISHES[dishId];
      if (!dish) continue;
      const v = foodVisual({ itemId: `x__${dishId}`, name: dish.n, isVeg: input.vegOnly ? true : dish.v, category: dish.c });
      if (v.kind === 'photo') candidates.push(v);
    }
    if (candidates.length) return candidates[input.restaurantId ? stableIndex(input.restaurantId, candidates.length) : 0];
  }
  const category = input.cuisines.map((c) => CUISINE_CATEGORY[c]).find(Boolean) ?? 'meals';
  return { kind: 'icon', category, icon: iconForCategory(category) };
}
