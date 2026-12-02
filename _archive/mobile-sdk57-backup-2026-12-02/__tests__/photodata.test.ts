// Food photos, module (a): the bundled set and the generated tables are complete, licensed and credited.
import { DISHES, DISH_PHOTO, FAMILY_OF, FAMILY_PHOTO, ITEMS_PER_DISH, NAME_INDEX, PHOTOS } from '@/data/photoData';
import { PHOTO_FILES } from '@/data/photoAssets';

declare const __dirname: string;
const fs = require('fs'); // same pattern as the other file-reading tests (no Node types in this project)
const path = require('path');
const FOOD = path.join(__dirname, '..', 'assets', 'food');
const ids = Object.keys(PHOTOS);
const ALLOWED_LICENCES = new Set(['CC0', 'CC BY-SA 4.0', 'CC BY-SA 3.0', 'Pexels License']);

describe('the bundled photo set', () => {
  test('84 approved photos, each with a bundled file and a require() entry', () => {
    expect(ids).toHaveLength(84);
    expect(Object.keys(PHOTO_FILES).sort()).toEqual([...ids].sort());
    for (const id of ids) expect(PHOTO_FILES[id]).toBeDefined();
  });
  test('the assets/food folder holds exactly those WebP files, nothing else', () => {
    const files = fs.readdirSync(FOOD);
    expect((files as string[]).every((f) => f.endsWith('.webp'))).toBe(true);
    expect(files).toHaveLength(ids.length);
    const js = fs.readFileSync(path.join(__dirname, '..', 'src', 'data', 'photoAssets.ts'), 'utf8');
    for (const f of files as string[]) expect(js).toContain(`assets/food/${f}`);
  });
  test('small on purpose: 640 px WebP, each file under 150 KB, the whole set under 4 MB', () => {
    let total = 0;
    for (const f of fs.readdirSync(FOOD)) {
      const size = fs.statSync(path.join(FOOD, f)).size;
      expect(size).toBeLessThan(150 * 1024);
      expect(fs.readFileSync(path.join(FOOD, f)).subarray(8, 12).toString('ascii')).toBe('WEBP');
      total += size;
    }
    expect(total).toBeLessThan(4 * 1024 * 1024);
  });
});

describe('licences and credits', () => {
  test('every photo has an allowed licence, an https licence link and an https source page', () => {
    for (const id of ids) {
      const p = PHOTOS[id];
      expect(ALLOWED_LICENCES.has(p.licence)).toBe(true);
      expect(p.licenceUrl).toMatch(/^https:\/\//);
      expect(p.pageUrl).toMatch(/^https:\/\/(commons\.wikimedia\.org|www\.pexels\.com)\//);
      expect(p.author.trim().length).toBeGreaterThan(1);
    }
  });
  test('the credit text names the author, the source and what was changed', () => {
    for (const id of ids) {
      const p = PHOTOS[id];
      expect(p.credit).toContain(p.author);
      if (p.source === 'Pexels') {
        expect(p.licence).toBe('Pexels License');
        expect(p.credit).toMatch(/ on Pexels\.$/);
      } else {
        expect(p.source).toBe('Wikimedia Commons');
        expect(p.credit).toContain(p.licence);
        expect(p.credit).toMatch(/via Wikimedia Commons\. Resized\.$/);
      }
    }
  });
  test('a CC BY-SA photo always says so in its credit', () => {
    for (const id of ids) if (PHOTOS[id].licence.startsWith('CC BY-SA')) expect(PHOTOS[id].credit).toContain('CC BY-SA');
  });
});

describe('the tables', () => {
  test('319 dishes and the 23,784 menu items they cover', () => {
    expect(Object.keys(DISHES)).toHaveLength(319);
    expect(Object.values(ITEMS_PER_DISH).reduce((a, b) => a + b, 0)).toBe(23784);
  });
  test('every dish photo belongs to a real dish and a real photo', () => {
    for (const [dish, pid] of Object.entries(DISH_PHOTO)) {
      expect(DISHES[dish]).toBeDefined();
      expect(PHOTOS[pid]).toBeDefined();
    }
  });
  test('every family photo exists and its veg/non-veg key matches the photo', () => {
    expect(Object.keys(FAMILY_PHOTO).length).toBeGreaterThan(10);
    for (const [key, pid] of Object.entries(FAMILY_PHOTO)) {
      expect(PHOTOS[pid]).toBeDefined();
      expect(PHOTOS[pid].veg).toBe(key.endsWith(':veg'));
    }
    for (const fam of Object.values(FAMILY_OF)) expect(typeof fam).toBe('string');
  });
  test('no photo is bundled without being used', () => {
    const used = new Set([...Object.values(DISH_PHOTO), ...Object.values(FAMILY_PHOTO)]);
    expect(ids.filter((id) => !used.has(id))).toEqual([]);
  });
  test('the name/alias index points at real dishes, and every dish name finds its own dish', () => {
    for (const dish of Object.values(NAME_INDEX)) expect(DISHES[dish]).toBeDefined();
    const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    for (const [id, d] of Object.entries(DISHES)) expect(NAME_INDEX[norm(d.n)]).toBe(id);
    expect(Object.keys(NAME_INDEX).length).toBeGreaterThan(1500);
  });
});
