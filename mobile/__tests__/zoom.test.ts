// The photo viewer's zoom maths (v1.1 feature 2A, src/lib/zoom.ts): the 1x to 3x cap, no empty band beside a zoomed
// photo, a fitted photo that never moves, pinch that keeps the point under the fingers still, and the double tap.
import {
  DOUBLE_TAP_SCALE,
  MAX_SCALE,
  MIN_SCALE,
  RESTING,
  clampScale,
  doubleTap,
  fitSize,
  fromCentre,
  maxOffset,
  panBy,
  settle,
  zoomAround,
  type Size,
  type ZoomState,
} from '@/lib/zoom';

const PHOTO: Size = { width: 640, height: 480 }; // the most common bundled shape (21 of 84); the others are tested below
const PHONE: Size = { width: 390, height: 844 };
const FIT = fitSize(PHOTO, PHONE); // 390 x 292.5

// A small seeded generator, so a failing case can be reproduced exactly.
function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const between = (r: () => number, lo: number, hi: number) => lo + r() * (hi - lo);

function inBounds(s: ZoomState, fitted: Size, box: Size) {
  const m = maxOffset(s.scale, fitted, box);
  return s.scale >= MIN_SCALE && s.scale <= MAX_SCALE && Math.abs(s.x) <= m.x + 1e-9 && Math.abs(s.y) <= m.y + 1e-9;
}

describe('the limits', () => {
  test('the cap is 1x to 3x (Saif, 2026-12-22) and a double tap stays inside it', () => {
    expect(MIN_SCALE).toBe(1);
    expect(MAX_SCALE).toBe(3);
    expect(DOUBLE_TAP_SCALE).toBeGreaterThan(MIN_SCALE);
    expect(DOUBLE_TAP_SCALE).toBeLessThanOrEqual(MAX_SCALE);
  });

  test('clampScale keeps every scale in range, and unreadable numbers mean fitted', () => {
    expect(clampScale(0.2)).toBe(1);
    expect(clampScale(1)).toBe(1);
    expect(clampScale(2.2)).toBe(2.2);
    expect(clampScale(3)).toBe(3);
    expect(clampScale(3.0001)).toBe(3);
    expect(clampScale(50)).toBe(3);
    expect(clampScale(-4)).toBe(1);
    expect(clampScale(NaN)).toBe(1);
    expect(clampScale(Infinity)).toBe(1);
  });
});

describe('fitting the photo', () => {
  test('a landscape photo on a phone fills the width and keeps its shape', () => {
    expect(FIT.width).toBeCloseTo(390);
    expect(FIT.height).toBeCloseTo(292.5);
  });

  test('a tall box or a wide box: the photo always fits inside, never cropped', () => {
    const wide = fitSize(PHOTO, { width: 1200, height: 300 });
    expect(wide.height).toBeCloseTo(300);
    expect(wide.width).toBeCloseTo(400);
    const r = rng(7);
    for (let i = 0; i < 500; i++) {
      const box = { width: between(r, 100, 2000), height: between(r, 100, 2000) };
      const f = fitSize(PHOTO, box);
      expect(f.width).toBeLessThanOrEqual(box.width + 1e-9);
      expect(f.height).toBeLessThanOrEqual(box.height + 1e-9);
      expect(f.width / f.height).toBeCloseTo(PHOTO.width / PHOTO.height);
      expect(Math.max(f.width / box.width, f.height / box.height)).toBeCloseTo(1); // touches one side
    }
  });

  test('a portrait photo (480x640, 12 of the bundled ones) fits the height on a wide box and the width on a phone', () => {
    const tall: Size = { width: 480, height: 640 };
    expect(fitSize(tall, { width: 800, height: 400 })).toEqual({ width: 300, height: 400 });
    const onPhone = fitSize(tall, PHONE);
    expect(onPhone.width).toBeCloseTo(390);
    expect(onPhone.height).toBeCloseTo(520);
    expect(maxOffset(1, onPhone, PHONE)).toEqual({ x: 0, y: 0 });
  });

  test('before the box has a size (first layout), nothing is drawn rather than a broken size', () => {
    expect(fitSize(PHOTO, { width: 0, height: 0 })).toEqual({ width: 0, height: 0 });
    expect(fitSize({ width: 0, height: 480 }, PHONE)).toEqual({ width: 0, height: 0 });
    expect(fitSize(PHOTO, { width: NaN, height: 800 })).toEqual({ width: 0, height: 0 });
  });
});

describe('where the photo may be', () => {
  test('at 1x the photo cannot move at all', () => {
    expect(maxOffset(1, FIT, PHONE)).toEqual({ x: 0, y: 0 });
    expect(settle({ scale: 1, x: 120, y: -80 }, FIT, PHONE)).toEqual(RESTING);
    expect(panBy(RESTING, 200, 300, FIT, PHONE)).toEqual(RESTING);
  });

  test('at 2x the photo may move exactly as far as it overhangs the box, and no further', () => {
    const m = maxOffset(2, FIT, PHONE);
    expect(m.x).toBeCloseTo((390 * 2 - 390) / 2); // 195
    expect(m.y).toBe(0); // 585 tall still fits in 844: no vertical travel
    const s = settle({ scale: 2, x: 999, y: 999 }, FIT, PHONE);
    expect(s.x).toBeCloseTo(195);
    expect(s.y).toBe(0);
    const t = settle({ scale: 2, x: -999, y: -5 }, FIT, PHONE);
    expect(t.x).toBeCloseTo(-195);
    expect(t.y).toBe(0);
  });

  test('a zoomed photo follows the finger: dragging right moves it right, by exactly the drag', () => {
    const start: ZoomState = { scale: 3, x: 0, y: 0 }; // 390 px sideways and about 16.75 px up/down of room
    expect(panBy(start, 50, 10, FIT, PHONE)).toEqual({ scale: 3, x: 50, y: 10 });
    expect(panBy(start, -50, -10, FIT, PHONE)).toEqual({ scale: 3, x: -50, y: -10 });
    expect(panBy({ scale: 3, x: 30, y: 0 }, 20, 0, FIT, PHONE).x).toBe(50); // from where it was, not from the centre
  });

  test('at 3x the photo overhangs vertically too, and the limit follows', () => {
    const m = maxOffset(3, FIT, PHONE);
    expect(m.x).toBeCloseTo(390);
    expect(m.y).toBeCloseTo((292.5 * 3 - 844) / 2); // 16.75
  });

  test('settle never returns -0 (a moved-back photo is exactly at rest)', () => {
    const s = settle({ scale: 1, x: -10, y: -10 }, FIT, PHONE);
    expect(Object.is(s.x, 0)).toBe(true);
    expect(Object.is(s.y, 0)).toBe(true);
  });

  test('settle keeps a valid place unchanged and is stable when applied twice', () => {
    const ok = { scale: 2.5, x: 40, y: 0 };
    expect(settle(ok, FIT, PHONE)).toEqual(ok);
    const r = rng(11);
    for (let i = 0; i < 500; i++) {
      const s = settle({ scale: between(r, -2, 6), x: between(r, -2000, 2000), y: between(r, -2000, 2000) }, FIT, PHONE);
      expect(settle(s, FIT, PHONE)).toEqual(s);
    }
  });
});

describe('pinch', () => {
  test('pinching at the centre zooms without moving', () => {
    expect(zoomAround(RESTING, 2, { x: 0, y: 0 }, FIT, PHONE)).toEqual({ scale: 2, x: 0, y: 0 });
  });

  test('pinching off-centre keeps the photo point under the fingers still (both axes have room here)', () => {
    const square: Size = { width: 400, height: 400 };
    const fit = fitSize(PHOTO, square); // 400 x 300: vertical room from 1.34x
    const before: ZoomState = { scale: 2, x: 20, y: 10 };
    const focal = { x: 60, y: 40 };
    const after = zoomAround(before, 2.5, focal, fit, square);
    const p0 = { x: (focal.x - before.x) / before.scale, y: (focal.y - before.y) / before.scale };
    const p1 = { x: (focal.x - after.x) / after.scale, y: (focal.y - after.y) / after.scale };
    expect(after.scale).toBe(2.5);
    expect(p1.x).toBeCloseTo(p0.x);
    expect(p1.y).toBeCloseTo(p0.y);
  });

  test('on a phone at 2x there is no vertical room, so a pinch never moves the photo up or down', () => {
    const after = zoomAround({ scale: 1.5, x: 20, y: 0 }, 2, { x: 60, y: 10 }, FIT, PHONE);
    expect(after.y).toBe(0);
    expect(after.scale).toBe(2);
  });

  test('pinching past 3x stops at 3x; pinching below 1x stops at fitted and centred', () => {
    expect(zoomAround({ scale: 2.8, x: 0, y: 0 }, 9, { x: 0, y: 0 }, FIT, PHONE).scale).toBe(3);
    expect(zoomAround({ scale: 2, x: 150, y: 0 }, 0.4, { x: 100, y: 50 }, FIT, PHONE)).toEqual(RESTING);
  });

  test('on each axis that is not at its limit, a pinch keeps the point under the fingers still (1,000 random pinches)', () => {
    const r = rng(23);
    const checked = { x: 0, y: 0 };
    for (let i = 0; i < 1000; i++) {
      const box = { width: between(r, 250, 900), height: between(r, 250, 900) };
      const fit = fitSize(PHOTO, box);
      const s0 = settle({ scale: between(r, 1, 3), x: between(r, -400, 400), y: between(r, -400, 400) }, fit, box);
      const target = between(r, 1, 3);
      const focal = { x: between(r, -box.width / 2, box.width / 2), y: between(r, -box.height / 2, box.height / 2) };
      const s1 = zoomAround(s0, target, focal, fit, box);
      expect(s1.scale).toBeCloseTo(target);
      const k = target / s0.scale;
      const raw = { x: focal.x - (focal.x - s0.x) * k, y: focal.y - (focal.y - s0.y) * k };
      const m = maxOffset(target, fit, box);
      if (Math.abs(raw.x) < m.x) {
        checked.x++;
        expect((focal.x - s1.x) / s1.scale).toBeCloseTo((focal.x - s0.x) / s0.scale);
      }
      if (Math.abs(raw.y) < m.y) {
        checked.y++;
        expect((focal.y - s1.y) / s1.scale).toBeCloseTo((focal.y - s0.y) / s0.scale);
      }
    }
    // the property was really exercised on both axes, not skipped every time
    expect(checked.x).toBeGreaterThan(100);
    expect(checked.y).toBeGreaterThan(100);
  });
});

describe('double tap', () => {
  test('a fitted photo zooms to 2.5x at the tapped point', () => {
    const s = doubleTap(RESTING, { x: 100, y: 0 }, FIT, PHONE);
    expect(s.scale).toBe(DOUBLE_TAP_SCALE);
    // the tapped photo point stays under the finger (inside the limits here)
    expect((100 - s.x) / s.scale).toBeCloseTo(100);
  });

  test('a tap near an edge zooms but never shows an empty band', () => {
    const s = doubleTap(RESTING, { x: 190, y: 400 }, FIT, PHONE);
    expect(inBounds(s, FIT, PHONE)).toBe(true);
    expect(s.scale).toBe(DOUBLE_TAP_SCALE);
  });

  test('a zoomed photo goes back to fitted and centred, whatever its zoom', () => {
    expect(doubleTap({ scale: 2.5, x: 50, y: 0 }, { x: 0, y: 0 }, FIT, PHONE)).toEqual(RESTING);
    expect(doubleTap({ scale: 1.2, x: 10, y: 0 }, { x: -100, y: 0 }, FIT, PHONE)).toEqual(RESTING);
    expect(doubleTap({ scale: 3, x: -200, y: 10 }, { x: 0, y: 0 }, FIT, PHONE)).toEqual(RESTING);
  });

  test('two double taps return a fitted photo to where it started', () => {
    expect(doubleTap(doubleTap(RESTING, { x: -80, y: 30 }, FIT, PHONE), { x: 5, y: 5 }, FIT, PHONE)).toEqual(RESTING);
  });
});

describe('every operation, on random input, lands inside the limits (2,000 random cases)', () => {
  test('no operation can leave the photo zoomed past 3x, below 1x, or with an empty band showing', () => {
    const r = rng(2026);
    for (let i = 0; i < 2000; i++) {
      const box = { width: between(r, 200, 1400), height: between(r, 200, 1400) };
      const fit = fitSize(PHOTO, box);
      const s0: ZoomState = { scale: between(r, -1, 5), x: between(r, -3000, 3000), y: between(r, -3000, 3000) };
      const p = { x: between(r, -box.width, box.width), y: between(r, -box.height, box.height) };
      for (const s of [
        settle(s0, fit, box),
        zoomAround(s0, between(r, -1, 6), p, fit, box),
        panBy(settle(s0, fit, box), between(r, -2000, 2000), between(r, -2000, 2000), fit, box),
        doubleTap(s0, p, fit, box),
      ]) {
        expect(inBounds(s, fit, box)).toBe(true);
        expect(Number.isFinite(s.x) && Number.isFinite(s.y) && Number.isFinite(s.scale)).toBe(true);
      }
    }
  });

  test('unreadable numbers from a gesture event never reach the screen', () => {
    for (const bad of [NaN, Infinity, -Infinity]) {
      const s = zoomAround({ scale: 2, x: bad, y: bad }, bad, { x: bad, y: bad }, FIT, PHONE);
      expect(Number.isFinite(s.x) && Number.isFinite(s.y) && Number.isFinite(s.scale)).toBe(true);
      const t = panBy({ scale: 2, x: 0, y: 0 }, bad, bad, FIT, PHONE);
      expect(t).toEqual({ scale: 2, x: 0, y: 0 });
    }
  });
});

describe('fromCentre', () => {
  test('a gesture point from the top-left corner is measured from the centre', () => {
    expect(fromCentre(195, 422, PHONE)).toEqual({ x: 0, y: 0 });
    expect(fromCentre(0, 0, PHONE)).toEqual({ x: -195, y: -422 });
    expect(fromCentre(NaN, 422, PHONE)).toEqual({ x: -195, y: 0 });
  });
});
