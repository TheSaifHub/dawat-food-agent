import { useEffect, useMemo, useRef, useState } from 'react';
import { View } from 'react-native';
import { AppText } from './AppText';
import { OsmCredit } from './OsmCredit';
import { PlainMap, MAP_HEIGHT } from './PlainMap';
import { leafletHtml } from '@/lib/osm';
import { separateEndpoints, type LatLon } from '@/lib/orders';
import { colors, radii } from '@/theme/tokens';

const GIVE_UP_MS = 10_000; // no tile by then: show the plain map instead

type Props = { from: LatLon; to: LatLon; rider: LatLon | null };

// The map page is the same Leaflet page the phone uses (lib/osm.ts), shown in an iframe. It posts its messages through
// window.ReactNativeWebView on a phone; in a frame that object does not exist, so this small shim forwards them to the app page,
// and the app page sends the rider's position in. The frame is sandboxed WITHOUT allow-same-origin: the Leaflet script it loads
// from a CDN can run, but it cannot read this app's localStorage (where the sign-in token is kept on the web).
const SHIM =
  '<script>window.ReactNativeWebView={postMessage:function(m){parent.postMessage(m,"*")}};' +
  'window.addEventListener("message",function(e){var d=e.data;if(d&&d.dawatRider&&window.setRider)window.setRider(d.dawatRider.lat,d.dawatRider.lon)});</script>';

export function webMapHtml(from: LatLon, to: LatLon): string {
  const html = leafletHtml({ from, to, rider: null });
  return html.replace('<div id="m"></div>', '<div id="m"></div>' + SHIM);
}

/** The tracking map on the web: Leaflet with OpenStreetMap tiles in a sandboxed frame, or the plain map if tiles do not arrive. */
export function TrackingMap({ from: realFrom, to: realTo, rider }: Props) {
  const { from, to } = useMemo(() => separateEndpoints(realFrom, realTo), [realFrom.lat, realFrom.lon, realTo.lat, realTo.lon]); // eslint-disable-line react-hooks/exhaustive-deps
  const [mode, setMode] = useState<'try' | 'tiles' | 'plain'>('try');
  const frame = useRef<HTMLIFrameElement | null>(null);
  const html = useMemo(() => webMapHtml(from, to), [from.lat, from.lon, to.lat, to.lon]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (mode !== 'try') return;
    const t = setTimeout(() => setMode((m) => (m === 'try' ? 'plain' : m)), GIVE_UP_MS);
    return () => clearTimeout(t);
  }, [mode]);

  const sendRider = () => {
    if (rider) frame.current?.contentWindow?.postMessage({ dawatRider: { lat: rider.lat, lon: rider.lon } }, '*');
  };

  useEffect(() => {
    if (mode !== 'plain') sendRider();
  }, [rider?.lat, rider?.lon, mode]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (mode === 'plain') return;
    const onMessage = (e: MessageEvent) => {
      if (e.source !== frame.current?.contentWindow) return; // only our own map frame
      try {
        const m = JSON.parse(String(e.data)) as { type: string; ok?: number; err?: number };
        if (m.type === 'fatal') setMode('plain');
        else if (m.type === 'tiles') {
          if ((m.ok ?? 0) > 0) setMode('tiles');
          else if ((m.err ?? 0) >= 4) setMode('plain');
        }
      } catch {
        // not ours
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [mode]);

  return (
    <View style={{ gap: 6 }}>
      <View style={{ height: MAP_HEIGHT, borderRadius: radii.md, overflow: 'hidden', backgroundColor: colors.surface }}>
        {mode === 'plain' ? (
          <PlainMap from={from} to={to} rider={rider} />
        ) : (
          <iframe
            ref={frame}
            title="Delivery map"
            srcDoc={html}
            sandbox="allow-scripts"
            onLoad={sendRider}
            style={{ border: 0, width: '100%', height: '100%' }}
          />
        )}
      </View>
      {mode === 'plain' ? (
        <AppText variant="caption" color={colors.muted}>
          Map tiles are not available right now, so this shows positions only.
        </AppText>
      ) : null}
      <OsmCredit />
    </View>
  );
}

export { PlainMap };
