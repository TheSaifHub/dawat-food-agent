import type { FillName } from '@/theme/tokens';

/**
 * The picture a food item gets when it has no photo: a plain icon on a soft tile in the app's palette. Icons are glyphs
 * from the MaterialCommunityIcons set that ships with Expo (drawn in code, no image files, no brands). The tile colour
 * is only decoration, never veg or non-veg. The icon is always `ink` on the tile (>= 10:1, checked by a test).
 */
export type FoodIcon = { glyph: string; fill: Extract<FillName, 'sky' | 'butter' | 'sage' | 'coralTint' | 'surface'> };

const ICONS: Record<string, FoodIcon> = {
  biryani: { glyph: 'pot-steam', fill: 'butter' },
  mandi: { glyph: 'pot-steam', fill: 'sage' },
  kebab: { glyph: 'grill', fill: 'coralTint' },
  starter: { glyph: 'food-drumstick', fill: 'sky' },
  curry: { glyph: 'pot-mix', fill: 'butter' },
  bread: { glyph: 'bread-slice', fill: 'sage' },
  rice: { glyph: 'rice', fill: 'sky' },
  noodles: { glyph: 'noodles', fill: 'butter' },
  soup: { glyph: 'bowl-mix', fill: 'sky' },
  salad: { glyph: 'leaf', fill: 'sage' },
  pizza: { glyph: 'pizza', fill: 'coralTint' },
  pasta: { glyph: 'pasta', fill: 'butter' },
  burger: { glyph: 'hamburger', fill: 'sky' },
  sandwich: { glyph: 'food-variant', fill: 'sage' },
  roll: { glyph: 'taco', fill: 'butter' },
  shawarma: { glyph: 'taco', fill: 'coralTint' },
  fried_chicken: { glyph: 'food-drumstick', fill: 'butter' },
  mexican: { glyph: 'taco', fill: 'sage' },
  continental: { glyph: 'food-steak', fill: 'sky' },
  breakfast: { glyph: 'egg-fried', fill: 'butter' },
  tiffin: { glyph: 'bowl-mix-outline', fill: 'sage' },
  meals: { glyph: 'silverware-fork-knife', fill: 'sky' },
  snack: { glyph: 'french-fries', fill: 'butter' },
  bakery: { glyph: 'food-croissant', fill: 'coralTint' },
  dessert: { glyph: 'cupcake', fill: 'coralTint' },
  drink: { glyph: 'cup-water', fill: 'sky' },
};
const DEFAULT_ICON: FoodIcon = { glyph: 'silverware-fork-knife', fill: 'surface' };

export const ICON_CATEGORIES = Object.keys(ICONS);

/** The icon for a menu category (the backend's `category` value). An unknown category gets the plain fork-and-knife. */
export function iconForCategory(category: string | null | undefined): FoodIcon {
  return (category && ICONS[category]) || DEFAULT_ICON;
}
