// Tap a food photo to see it full screen, pinch or double tap to zoom (v1.1 feature 2A, docs/V1_1_PLAN.md 3.2).
// Decided by Saif (2026-12-22): menu dish photos and chat card photos only (not restaurant cards); 1x to 3x; the label
// "Illustrative photo, not this restaurant's own food" plus the photo credit.
//
// Layout: a light band on top (the showcase note, the dish name, Close), the photo on navy, a light band below (the label,
// this photo's credit and licence links). Every text and fill pair is one the contrast test already covers.
import { Component, type ReactNode } from 'react';
import { Image, type ImageSourcePropType, KeyboardAvoidingView, Modal, Platform, Pressable, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText } from './AppText';
import { CreditLink } from './PhotoCredits';
import { ShowcaseNote } from './ShowcaseNote';
import { PHOTOS } from '@/data/photoData';
import { PHOTO_SIZES } from '@/data/photoSizes';
import { KEYBOARD_BEHAVIOR } from '@/lib/keyboard';
import { useReduceMotion } from '@/lib/motion';
import { MIN_TARGET, colors } from '@/theme/tokens';

export const PHOTO_VIEWER_LABEL = "Illustrative photo, not this restaurant's own food";
export const ALL_CREDITS_HINT = 'All photo credits: Profile, About Dawat.';

type ZoomModule = typeof import('./ZoomablePhoto');

// undefined = not tried yet, null = failed to load (stays failed: no retry loop on every open)
let zoomModule: ZoomModule | null | undefined;

/**
 * Load the gesture code the first time a photo is opened, never at app start. If the installed app cannot load it, the
 * viewer still opens, with the photo fitted and no zoom.
 */
export function loadZoom(): ZoomModule | null {
  if (zoomModule !== undefined) return zoomModule;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports -- deliberate lazy load: keeps the gesture libraries off the app-start path
    zoomModule = require('./ZoomablePhoto') as ZoomModule;
  } catch {
    zoomModule = null;
  }
  return zoomModule;
}

/**
 * Zoom is OFF on the web version (Saif, 2026-12-22) until it has been tried on a real iPhone: in a phone browser a
 * pinch can zoom the whole page instead of the photo. On web the viewer still opens full screen with the plain photo,
 * and the gesture code is never loaded. Android (and iOS native) are unchanged.
 */
export function zoomAllowed(os: string = Platform.OS): boolean {
  return os !== 'web';
}

/** Tests only: forget the earlier load attempt. */
export function resetZoomLoaderForTests(): void {
  zoomModule = undefined;
}

/** The plain photo: fitted, no gestures. Used when the zoom code cannot load or fails while drawing. */
export function PlainPhoto({ source, label }: { source: ImageSourcePropType; label: string }) {
  return (
    <View style={{ flex: 1, padding: 8 }}>
      <Image
        testID="plain-photo"
        source={source}
        resizeMode="contain"
        accessible
        accessibilityRole="image"
        accessibilityLabel={`Illustrative photo: ${label}`}
        style={{ flex: 1, width: '100%' }}
      />
    </View>
  );
}

/** If the zoomable photo throws while drawing, show the plain photo instead of a broken screen. */
class ZoomFallback extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function PhotoViewer({
  visible,
  photoId,
  source,
  title,
  onClose,
}: {
  visible: boolean;
  photoId: string;
  source: ImageSourcePropType;
  title: string;
  onClose: () => void;
}) {
  const reduce = useReduceMotion();
  const meta = PHOTOS[photoId];
  const size = PHOTO_SIZES[photoId];
  const plain = <PlainPhoto source={source} label={title} />;
  // No known size means the zoom limits could not be worked out: show the plain photo rather than guess.
  const zoom = visible && size && zoomAllowed() ? loadZoom() : null;

  return (
    <Modal
      testID="photo-viewer"
      visible={visible}
      animationType={reduce ? 'none' : 'fade'}
      onRequestClose={onClose}
      accessibilityViewIsModal
      statusBarTranslucent
      navigationBarTranslucent
    >
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.page }} edges={['top', 'left', 'right', 'bottom']}>
        {/* No text field here, so the keyboard never opens; the wrapper keeps the app-wide rule that every Modal
            handles the keyboard itself (__tests__/keyboard.test.tsx), should one ever be added. */}
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={KEYBOARD_BEHAVIOR}>
        <ShowcaseNote />
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingVertical: 4 }}>
          <AppText variant="title" weight={800} accessibilityRole="header" style={{ flex: 1 }} numberOfLines={2}>
            {title}
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Close photo"
            onPress={onClose}
            style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}
          >
            <AppText weight={700} color={colors.navy}>
              Close
            </AppText>
          </Pressable>
        </View>

        <View testID="photo-stage" style={{ flex: 1, backgroundColor: colors.navy }}>
          {zoom ? (
            <ZoomFallback fallback={plain}>
              <zoom.ZoomablePhoto source={source} photoSize={size} label={title} reduceMotion={reduce} onSingleTap={onClose} />
            </ZoomFallback>
          ) : (
            plain
          )}
        </View>

        <View style={{ paddingHorizontal: 16, paddingTop: 8, paddingBottom: 4 }}>
          <AppText variant="caption" weight={600} color={colors.ink}>
            {PHOTO_VIEWER_LABEL}
          </AppText>
          {meta ? (
            <>
              <CreditLink text={meta.credit} url={meta.pageUrl} hint={`Opens the photo page on ${meta.source}`} />
              <CreditLink text={`Licence: ${meta.licence}`} url={meta.licenceUrl} hint="Opens the licence" muted />
            </>
          ) : null}
          <AppText variant="caption" color={colors.muted}>
            {ALL_CREDITS_HINT}
          </AppText>
        </View>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </Modal>
  );
}
