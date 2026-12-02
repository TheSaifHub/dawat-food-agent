// The restaurant and delivery markers must not sit on top of each other when they are (nearly) the same place.
import { render, screen, act } from '@testing-library/react-native';
import { separateEndpoints, MIN_MARKER_GAP_M, type LatLon } from '@/lib/orders';
import { TrackingMap } from '@/components/TrackingMap';

let mockWebProps: { source: { html: string }; onError: () => void } | null = null;
const mockInject = jest.fn();
jest.mock('react-native-webview', () => {
  const React = require('react'); // eslint-disable-line @typescript-eslint/no-require-imports
  return {
    WebView: React.forwardRef((props: { source: { html: string }; onError: () => void }, ref: React.Ref<unknown>) => {
      mockWebProps = props;
      React.useImperativeHandle(ref, () => ({ injectJavaScript: mockInject }));
      return null;
    }),
  };
});

// plain haversine, written here independently of the code under test
const metres = (a: LatLon, b: LatLon) => {
  const R = 6371008.8, rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
};
const SPOT: LatLon = { lat: 17.4435, lon: 78.3772 };

describe('separateEndpoints', () => {
  test('the very same spot (0 km): the two markers end up the minimum gap apart, centred on the real spot', () => {
    const r = separateEndpoints(SPOT, SPOT);
    expect(metres(r.from, r.to)).toBeGreaterThanOrEqual(MIN_MARKER_GAP_M - 0.5);
    expect(metres(r.from, r.to)).toBeLessThan(MIN_MARKER_GAP_M + 0.5);
    expect((r.from.lat + r.to.lat) / 2).toBeCloseTo(SPOT.lat, 9);
    expect((r.from.lon + r.to.lon) / 2).toBeCloseTo(SPOT.lon, 9);
    expect(r.from.lon).toBeLessThan(r.to.lon); // restaurant to the west, you to the east: always the same way round
  });
  test('two points 20 m apart are pushed to the minimum gap, keeping their direction and midpoint', () => {
    const to = { lat: SPOT.lat, lon: SPOT.lon + 20 / (111320 * Math.cos((SPOT.lat * Math.PI) / 180)) };
    expect(metres(SPOT, to)).toBeCloseTo(20, 0);
    const r = separateEndpoints(SPOT, to);
    expect(metres(r.from, r.to)).toBeCloseTo(MIN_MARKER_GAP_M, 0);
    expect(r.to.lon).toBeGreaterThan(r.from.lon);
    expect((r.from.lon + r.to.lon) / 2).toBeCloseTo((SPOT.lon + to.lon) / 2, 9);
  });
  test('points that are already far enough apart come back exactly as they were', () => {
    const far = { lat: SPOT.lat + 0.01, lon: SPOT.lon + 0.01 };
    const r = separateEndpoints(SPOT, far);
    expect(r.from).toBe(SPOT);
    expect(r.to).toBe(far);
    const edge = { lat: SPOT.lat, lon: SPOT.lon + 61 / (111320 * Math.cos((SPOT.lat * Math.PI) / 180)) };
    expect(separateEndpoints(SPOT, edge).to).toBe(edge);
  });
  test('property: for 2000 random pairs the result is never closer than the gap, the midpoint is kept, and far pairs are untouched', () => {
    let seed = 12345;
    const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 2 ** 32);
    for (let i = 0; i < 2000; i++) {
      const a = { lat: 17.2 + rnd() * 0.4, lon: 78.2 + rnd() * 0.4 };
      const spread = [0, 1e-6, 1e-4, 5e-4, 1e-3, 1e-2][i % 6];
      const b = { lat: a.lat + (rnd() - 0.5) * spread, lon: a.lon + (rnd() - 0.5) * spread };
      const r = separateEndpoints(a, b);
      expect(metres(r.from, r.to)).toBeGreaterThanOrEqual(Math.min(metres(a, b), MIN_MARKER_GAP_M) - 0.5);
      if (metres(a, b) < MIN_MARKER_GAP_M - 0.5) expect(metres(r.from, r.to)).toBeGreaterThanOrEqual(MIN_MARKER_GAP_M - 0.5);
      expect((r.from.lat + r.to.lat) / 2).toBeCloseTo((a.lat + b.lat) / 2, 9);
      if (metres(a, b) >= MIN_MARKER_GAP_M) expect(r).toEqual({ from: a, to: b });
    }
  });
  test('odd input is left alone and never throws', () => {
    const nan = { lat: NaN, lon: NaN };
    expect(() => separateEndpoints(nan, SPOT)).not.toThrow();
    expect(separateEndpoints(nan, SPOT).from).toBe(nan);
  });
});

describe('the tracking map', () => {
  const coords = (html: string) => {
    const m = /const from = \[([-\d.]+), ([-\d.]+)\], to = \[([-\d.]+), ([-\d.]+)\]/.exec(html)!;
    return { from: { lat: +m[1], lon: +m[2] }, to: { lat: +m[3], lon: +m[4] } };
  };
  beforeEach(() => {
    mockWebProps = null;
    mockInject.mockClear();
  });

  test('0 km: the map page is given two different marker positions', async () => {
    await render(<TrackingMap from={SPOT} to={SPOT} rider={null} />);
    const c = coords(mockWebProps!.source.html);
    expect(metres(c.from, c.to)).toBeGreaterThanOrEqual(MIN_MARKER_GAP_M - 0.5);
  });
  test('far apart: the map page gets the real positions, untouched', async () => {
    const to = { lat: SPOT.lat + 0.02, lon: SPOT.lon + 0.01 };
    await render(<TrackingMap from={SPOT} to={to} rider={null} />);
    expect(coords(mockWebProps!.source.html)).toEqual({ from: SPOT, to });
  });
  test('the rider is placed where the server says, never nudged', async () => {
    const rider = { lat: 17.4436, lon: 78.3773 };
    await render(<TrackingMap from={SPOT} to={SPOT} rider={rider} />);
    expect(mockInject.mock.calls.some((c) => String(c[0]).includes(`setRider(${rider.lat}, ${rider.lon})`))).toBe(true);
  });
  test('the plain fallback map also draws the two dots apart at 0 km', async () => {
    await render(<TrackingMap from={SPOT} to={SPOT} rider={null} />);
    await act(async () => mockWebProps!.onError()); // tiles refused: the plain map takes over
    const map = screen.getByLabelText(/Positions: Restaurant, You/);
    // lay it out, so the dots get pixel positions
    await act(async () => map.props.onLayout({ nativeEvent: { layout: { width: 320, height: 280 } } }));
    type Node = { props?: { style?: { borderRadius?: number; position?: string; left?: number; top?: number } }; children?: (Node | string)[] | null };
    const dots: Node[] = [];
    const walk = (n: Node | string | null) => {
      if (!n || typeof n === 'string') return;
      if (n.props?.style?.borderRadius === 11 && n.props.style.position === 'absolute') dots.push(n);
      (n.children ?? []).forEach(walk);
    };
    walk(screen.toJSON() as unknown as Node);
    expect(dots).toHaveLength(2);
    const [a, b] = dots.map((d) => ({ x: d.props!.style!.left!, y: d.props!.style!.top! }));
    expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(22); // more than one dot's width apart: they do not overlap
  });
});
