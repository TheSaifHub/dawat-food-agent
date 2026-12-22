// The maths of the full-screen photo viewer (v1.1 feature 2A): how far a photo may zoom, where it may move, and what a
// double tap does. Pure numbers, no React, so every rule is tested on its own (__tests__/zoom.test.ts).
//
// Each function carries the 'worklet' directive: the gesture callbacks run on the UI thread and call these directly.
// Outside a worklet (tests, the JS thread) they are ordinary functions.
//
// Coordinates: x and y are measured from the CENTRE of the viewer box. The photo is drawn "contain"-fitted in the box,
// then moved by (x, y) and scaled by `scale` around its own centre, so a photo point p (from the centre) appears at
// p * scale + (x, y).

/** No zooming out below the fitted size. */
export const MIN_SCALE = 1;
/** Saif's cap (2026-12-22): the photos are 640 px on the long side, so beyond 3x they only get softer. */
export const MAX_SCALE = 3;
/** Where a double tap on a fitted photo takes it. */
export const DOUBLE_TAP_SCALE = 2.5;

export type Size = { width: number; height: number };
export type Point = { x: number; y: number };
export type ZoomState = { scale: number; x: number; y: number };

export const RESTING: ZoomState = { scale: MIN_SCALE, x: 0, y: 0 };

function finite(n: number, fallback: number): number {
  'worklet';
  return Number.isFinite(n) ? n : fallback;
}

/** The largest size with the photo's shape that fits inside the box (the photo is never cropped at 1x). */
export function fitSize(photo: Size, box: Size): Size {
  'worklet';
  if (!(photo.width > 0) || !(photo.height > 0) || !(box.width > 0) || !(box.height > 0)) return { width: 0, height: 0 };
  const k = Math.min(box.width / photo.width, box.height / photo.height);
  return { width: photo.width * k, height: photo.height * k };
}

/** A scale inside [MIN_SCALE, MAX_SCALE]. Anything unreadable means "fitted". */
export function clampScale(scale: number): number {
  'worklet';
  const s = finite(scale, MIN_SCALE);
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, s));
}

/** How far the photo may move from the centre on each axis: only as far as it is larger than the box, never further. */
export function maxOffset(scale: number, fitted: Size, box: Size): Point {
  'worklet';
  const s = clampScale(scale);
  return {
    x: Math.max(0, (fitted.width * s - box.width) / 2),
    y: Math.max(0, (fitted.height * s - box.height) / 2),
  };
}

/** The scale kept in range and the photo pulled back so no empty band shows beside it. */
export function settle(state: ZoomState, fitted: Size, box: Size): ZoomState {
  'worklet';
  const scale = clampScale(state.scale);
  const m = maxOffset(scale, fitted, box);
  const x = Math.min(m.x, Math.max(-m.x, finite(state.x, 0)));
  const y = Math.min(m.y, Math.max(-m.y, finite(state.y, 0)));
  return { scale, x: x === 0 ? 0 : x, y: y === 0 ? 0 : y }; // no -0
}

/**
 * Zoom to `nextScale` keeping the photo point under `focal` (from the centre) where it is, as fingers expect, then settle.
 */
export function zoomAround(state: ZoomState, nextScale: number, focal: Point, fitted: Size, box: Size): ZoomState {
  'worklet';
  const from = clampScale(state.scale);
  const to = clampScale(nextScale);
  const k = to / from;
  const fx = finite(focal.x, 0);
  const fy = finite(focal.y, 0);
  return settle({ scale: to, x: fx - (fx - finite(state.x, 0)) * k, y: fy - (fy - finite(state.y, 0)) * k }, fitted, box);
}

/** Move by a finger's travel since the gesture started, from where the photo was then, then settle. */
export function panBy(start: ZoomState, dx: number, dy: number, fitted: Size, box: Size): ZoomState {
  'worklet';
  return settle({ scale: start.scale, x: finite(start.x, 0) + finite(dx, 0), y: finite(start.y, 0) + finite(dy, 0) }, fitted, box);
}

/** A double tap: a zoomed photo goes back to fitted; a fitted one zooms to DOUBLE_TAP_SCALE at the tapped point. */
export function doubleTap(state: ZoomState, at: Point, fitted: Size, box: Size): ZoomState {
  'worklet';
  if (clampScale(state.scale) > MIN_SCALE + 0.01) return RESTING;
  return zoomAround(RESTING, DOUBLE_TAP_SCALE, at, fitted, box);
}

/** A point given from the box's top-left corner (as gesture events give it), measured from the centre instead. */
export function fromCentre(px: number, py: number, box: Size): Point {
  'worklet';
  return { x: finite(px, 0) - box.width / 2, y: finite(py, 0) - box.height / 2 };
}
