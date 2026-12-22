"""Planted bugs for v1.1 feature 2A (tap a food photo, full screen, pinch to zoom).

Each mutant changes one line, runs the related Jest files, and restores the file byte for byte (asserted).
A mutant that still passes is MISSED. Run from the repo root:  .venv\\Scripts\\python mobile\\scripts\\mutants_photo_zoom.py [group]
Groups: zoom (src/lib/zoom.ts), viewer (PhotoViewer + ZoomablePhoto), wiring (which photos open it). No group = all.
"""
import pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
Z = 'mobile/src/lib/zoom.ts'

ZOOM = [
    ('cap raised to 4x', Z, 'export const MAX_SCALE = 3;', 'export const MAX_SCALE = 4;'),
    ('zoom-out below 1x allowed', Z, 'export const MIN_SCALE = 1;', 'export const MIN_SCALE = 0.5;'),
    ('double tap past the cap', Z, 'export const DOUBLE_TAP_SCALE = 2.5;', 'export const DOUBLE_TAP_SCALE = 3.5;'),
    ('clamp forgets the top', Z, 'return Math.min(MAX_SCALE, Math.max(MIN_SCALE, s));', 'return Math.max(MIN_SCALE, s);'),
    ('NaN scale passes through', Z, "const s = finite(scale, MIN_SCALE);", "const s = scale;"),
    ('fit crops (cover instead of contain)', Z, 'const k = Math.min(box.width / photo.width, box.height / photo.height);', 'const k = Math.max(box.width / photo.width, box.height / photo.height);'),
    ('fit ignores a zero box', Z, "if (!(photo.width > 0) || !(photo.height > 0) || !(box.width > 0) || !(box.height > 0)) return { width: 0, height: 0 };", ''),
    ('travel is the full overhang, not half', Z, 'x: Math.max(0, (fitted.width * s - box.width) / 2),', 'x: Math.max(0, fitted.width * s - box.width),'),
    ('travel allowed at 1x', Z, 'y: Math.max(0, (fitted.height * s - box.height) / 2),', 'y: Math.abs((fitted.height * s - box.height) / 2),'),
    ('settle forgets the left edge', Z, 'const x = Math.min(m.x, Math.max(-m.x, finite(state.x, 0)));', 'const x = Math.min(m.x, finite(state.x, 0));'),
    ('settle forgets y entirely', Z, 'const y = Math.min(m.y, Math.max(-m.y, finite(state.y, 0)));', 'const y = finite(state.y, 0);'),
    ('settle returns -0', Z, 'return { scale, x: x === 0 ? 0 : x, y: y === 0 ? 0 : y }; // no -0', 'return { scale, x, y };'),
    ('pinch scales the wrong way round', Z, 'const k = to / from;', 'const k = from / to;'),
    ('pinch ignores the fingers', Z, 'return settle({ scale: to, x: fx - (fx - finite(state.x, 0)) * k, y: fy - (fy - finite(state.y, 0)) * k }, fitted, box);', 'return settle({ scale: to, x: finite(state.x, 0) * k, y: finite(state.y, 0) * k }, fitted, box);'),
    ('pinch result not settled', Z, 'return settle({ scale: to, x: fx - (fx - finite(state.x, 0)) * k, y: fy - (fy - finite(state.y, 0)) * k }, fitted, box);', 'return { scale: to, x: fx - (fx - finite(state.x, 0)) * k, y: fy - (fy - finite(state.y, 0)) * k };'),
    ('pan not settled', Z, 'return settle({ scale: start.scale, x: finite(start.x, 0) + finite(dx, 0), y: finite(start.y, 0) + finite(dy, 0) }, fitted, box);', 'return { scale: start.scale, x: finite(start.x, 0) + finite(dx, 0), y: finite(start.y, 0) + finite(dy, 0) };'),
    ('pan moves the wrong way', Z, 'x: finite(start.x, 0) + finite(dx, 0), y: finite(start.y, 0) + finite(dy, 0) }, fitted, box);', 'x: finite(start.x, 0) - finite(dx, 0), y: finite(start.y, 0) - finite(dy, 0) }, fitted, box);'),
    ('double tap never zooms out', Z, 'if (clampScale(state.scale) > MIN_SCALE + 0.01) return RESTING;', 'if (false) return RESTING;'),
    ('double tap zooms at the centre, not the finger', Z, 'return zoomAround(RESTING, DOUBLE_TAP_SCALE, at, fitted, box);', 'return zoomAround(RESTING, DOUBLE_TAP_SCALE, { x: 0, y: 0 }, fitted, box);'),
    ('fromCentre forgets half the box', Z, "return { x: finite(px, 0) - box.width / 2, y: finite(py, 0) - box.height / 2 };", "return { x: finite(px, 0) - box.width, y: finite(py, 0) - box.height / 2 };"),
]

ZP = 'mobile/src/components/ZoomablePhoto.tsx'
PV = 'mobile/src/components/PhotoViewer.tsx'
FI = 'mobile/src/components/FoodImage.tsx'
MP = 'mobile/src/components/MenuParts.tsx'
CP = 'mobile/src/components/ChatParts.tsx'
RC = 'mobile/src/components/RestaurantCard.tsx'

VIEWER = [
    ('pinch fingers taken from the corner, not the centre', ZP, 'fromCentre(e.focalX, e.focalY, box), fitted, box);', '{ x: e.focalX, y: e.focalY }, fitted, box);'),
    ('pinch change read as an absolute scale', ZP, 'scale.value * e.scaleChange, fromCentre', 'e.scaleChange, fromCentre'),
    ('pan reads the total travel, not the change', ZP, 'e.changeX, e.changeY, fitted, box);', 'e.translationX ?? 0, e.translationY ?? 0, fitted, box);'),
    ('double tap needs only one tap', ZP, 'numberOfTaps: 2,', 'numberOfTaps: 1,'),
    ('single tap runs on the UI thread', ZP, "testID: 'photo-tap',\n    runOnJS: true,", "testID: 'photo-tap',"),
    ('single tap wins over double tap', ZP, 'useExclusiveGestures(twice, once)', 'useExclusiveGestures(once, twice)'),
    ('pinch left out of the gesture', ZP, 'useSimultaneousGestures(pinch, pan, taps)', 'useSimultaneousGestures(pan, taps)'),
    ('reduce motion ignored on double tap', ZP, 'if (reduceMotion) {', 'if (false) {'),
    ('real photo size ignored (640x480 assumed)', ZP, 'const fitted = fitSize(photoSize, box);', 'const fitted = fitSize({ width: 640, height: 480 }, box);'),
    ('no gesture root inside the Modal', ZP, [('<GestureHandlerRootView style={{ flex: 1 }}>', '<View style={{ flex: 1 }}>'), ('</GestureHandlerRootView>', '</View>')]),
    ('label shortened', PV, 'export const PHOTO_VIEWER_LABEL = "Illustrative photo, not this restaurant\'s own food";', 'export const PHOTO_VIEWER_LABEL = "Illustrative photo";'),
    ('credit link opens the licence', PV, 'url={meta.pageUrl}', 'url={meta.licenceUrl}'),
    ('Close button does nothing', PV, 'accessibilityLabel="Close photo"\n            onPress={onClose}', 'accessibilityLabel="Close photo"\n            onPress={() => {}}'),
    ('Android back does nothing', PV, 'onRequestClose={onClose}', 'onRequestClose={() => {}}'),
    ('single tap on the photo does not close', PV, 'onSingleTap={onClose}', 'onSingleTap={() => {}}'),
    ('a load failure is not caught', PV, '  } catch {\n    zoomModule = null;\n  }', '  } finally {\n  }'),
    ('a load failure is retried on every open', PV, '  if (zoomModule !== undefined) return zoomModule;\n', ''),
    ('a draw failure is not caught', PV, 'return this.state.failed ? this.props.fallback : this.props.children;', 'return this.props.children;'),
    ('zoom offered with no known size', PV, 'const zoom = visible && size && zoomAllowed() ? loadZoom() : null;', 'const zoom = visible && zoomAllowed() ? loadZoom() : null;'),
    ('reduce motion ignored on open', PV, "animationType={reduce ? 'none' : 'fade'}", "animationType=\"fade\""),
    ('showcase note left out', PV, '        <ShowcaseNote />\n', ''),
    ('pointer to all credits left out', PV, '            {ALL_CREDITS_HINT}\n', ''),
    ('zoom left on for web', PV, "return os !== 'web';", 'return true;'),
    ('zoom turned off everywhere', PV, "return os !== 'web';", 'return false;'),
    ('zoom turned off on Android instead of web', PV, "return os !== 'web';", "return os !== 'android';"),
    ('the switch is not used when opening', PV, 'visible && size && zoomAllowed() ? loadZoom()', 'visible && size ? loadZoom()'),
    ('the platform is read once at import, not when opening', PV, 'export function zoomAllowed(os: string = Platform.OS): boolean {', "const OS_AT_IMPORT = Platform.OS;\nexport function zoomAllowed(os: string = OS_AT_IMPORT): boolean {"),
    ('zoom code imported at load time', PV, "import { PHOTO_SIZES } from '@/data/photoSizes';", "import { PHOTO_SIZES } from '@/data/photoSizes';\nimport { ZoomablePhoto as EagerZoom } from './ZoomablePhoto';\nvoid EagerZoom;"),
]

WIRING = [
    ('an icon tile opens the viewer', FI, "if (visual.kind !== 'photo') return <FoodImage visual={visual} size={size} alt={alt} />;", "if (visual.kind !== 'photo' && size < 0) return <FoodImage visual={visual} size={size} alt={alt} />;"),
    ('small chat photos lose the 44 pt target', FI, 'minWidth: Math.max(size, MIN_TARGET), minHeight: Math.max(size, MIN_TARGET)', 'minWidth: size, minHeight: size'),
    ('viewer titled with the photo label, not the dish', FI, 'title={alt} onClose', 'title={visual.label} onClose'),
    ('viewer opens already closed', FI, 'onPress={() => setOpen(true)}', 'onPress={() => setOpen(false)}'),
    ('menu rows not zoomable', MP, [("import { ZoomableFoodImage } from './FoodImage';", "import { FoodImage as ZoomableFoodImage } from './FoodImage';")]),
    ('order card lines not zoomable', CP, '<ZoomableFoodImage visual={visuals[i]} size={40} alt={l.name} />', '<FoodImageNoZoom visual={visuals[i]} size={40} alt={l.name} />', ),
    ('plan options not zoomable', CP, '<ZoomableFoodImage visual={foodVisual({ name: i.name, isVeg: i.is_veg })} size={40} alt={i.name} />', '<FoodImageNoZoom visual={foodVisual({ name: i.name, isVeg: i.is_veg })} size={40} alt={i.name} />'),
    ('restaurant cards zoomable', RC, [("import { FoodImage, IllustrativeNote } from './FoodImage';", "import { ZoomableFoodImage as FoodImage, IllustrativeNote } from './FoodImage';")]),
]
# The two ChatParts mutants need the plain image under another name.
_CP_IMPORT = ("import { IllustrativeNote, ZoomableFoodImage } from './FoodImage';", "import { FoodImage as FoodImageNoZoom, IllustrativeNote, ZoomableFoodImage } from './FoodImage';")

VIEW_TESTS = ['__tests__/photoviewer.test.tsx', '__tests__/photoviewer-fallback.test.tsx']

GROUPS = {
    'zoom': (ZOOM, ['__tests__/zoom.test.ts']),
    'viewer': (VIEWER, VIEW_TESTS),
    'wiring': (WIRING, VIEW_TESTS + ['__tests__/photoui.test.tsx', '__tests__/a11y.test.ts']),
}


def pairs(m):
    """A mutant is (name, file, old, new) or (name, file, [(old, new), ...])."""
    name, rel = m[0], m[1]
    if len(m) == 3:
        return name, rel, list(m[2])
    out = [(m[2], m[3])]
    if rel == CP:
        out.append(_CP_IMPORT)
    return name, rel, out


def run(tests):
    cmd = 'npx jest ' + ' '.join(tests)
    r = subprocess.run(cmd, shell=True, cwd=ROOT / 'mobile', capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    return r.returncode == 0


def main():
    wanted = sys.argv[1:] or list(GROUPS)
    missed, total = [], 0
    for g in wanted:
        mutants, tests = GROUPS[g]
        if not run(tests):
            print('baseline FAILED for', g)
            sys.exit(2)
        for m in mutants:
            name, rel, edits = pairs(m)
            total += 1
            p = ROOT / rel
            orig = p.read_bytes()
            text = orig.decode('utf-8')
            crlf = '\r\n' in text
            out = text.replace('\r\n', '\n')
            bad = [old for old, _ in edits if out.count(old) != 1]
            if bad:
                print('SKIP (a pattern is not found exactly once):', name, bad)
                missed.append(name)
                continue
            for old, new in edits:
                out = out.replace(old, new)
            p.write_bytes((out.replace('\n', '\r\n') if crlf else out).encode('utf-8'))
            try:
                passed = run(tests)
            finally:
                p.write_bytes(orig)
            assert p.read_bytes() == orig, f'{rel} not restored'
            print('MISSED' if passed else 'caught', f'[{g}]', name)
            if passed:
                missed.append(name)
    print(f'{total - len(missed)} of {total} caught; missed: {missed or "none"}')


if __name__ == '__main__':
    main()
