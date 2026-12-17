import { AccessibilityInfo } from 'react-native';
import { act, render, screen } from '@testing-library/react-native';
import { Loading } from '@/components/LoadState';
import { Bone, SkeletonGroup } from '@/components/Skeleton';
import { forgetMotionAnswerForTests, useReduceMotion } from '@/lib/motion';
import { Text } from 'react-native';

type Listener = (v: boolean) => void;
let listener: Listener | null = null;
let answer: ((v: boolean) => void) | null = null;
function mockMotion(reduce: boolean | 'pending') {
  jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockImplementation(
    () => (reduce === 'pending' ? new Promise<boolean>((r) => (answer = r)) : Promise.resolve(reduce)),
  );
  jest.spyOn(AccessibilityInfo, 'addEventListener').mockImplementation(((_: string, l: Listener) => {
    listener = l;
    return { remove: () => (listener = null) };
  }) as never);
}

beforeAll(async () => {
  // warm-up: the first render in a file compiles modules (see M8.1)
  await render(<Loading slow={false} />);
});
afterEach(() => jest.restoreAllMocks());
beforeEach(() => forgetMotionAnswerForTests());

describe('Loading skeletons', () => {
  test('announces one "Loading" label and shows no fake text or numbers', async () => {
    mockMotion(true);
    await render(<Loading slow={false} shape="cards" />);
    expect(await screen.findByLabelText('Loading')).toBeTruthy();
    expect(screen.queryByText(/₹|\d/)).toBeNull();
    expect(screen.queryByText('Waking up the Dawat server, this can take up to a minute...')).toBeNull();
  });

  test('every shape renders and hides its shapes from screen readers', async () => {
    mockMotion(true);
    for (const shape of ['cards', 'tiles', 'rows'] as const) {
      const { unmount } = await render(<Loading slow={false} shape={shape} />);
      expect(screen.getByTestId('skeleton-group', { includeHiddenElements: true }).props.importantForAccessibility).toBe('no-hide-descendants');
      await unmount();
    }
  });

  test('after 4 s (slow) it says Waking up Dawat AI and announces it', async () => {
    mockMotion(true);
    await render(<Loading slow shape="rows" />);
    expect(await screen.findByText('Waking up the Dawat server, this can take up to a minute...')).toBeTruthy();
    expect(screen.getByLabelText(/Waking up the Dawat server/)).toBeTruthy();
  });
});

describe('reduce motion', () => {
  function Probe() {
    return <Text>{useReduceMotion() ? 'still' : 'moving'}</Text>;
  }

  test('is still until the phone answers, then follows the setting live', async () => {
    mockMotion('pending');
    await render(<Probe />);
    expect(screen.getByText('still')).toBeTruthy(); // nothing moves before the phone has answered
    await act(async () => answer?.(false));
    expect(await screen.findByText('moving')).toBeTruthy();
    await act(async () => listener?.(true));
    expect(screen.getByText('still')).toBeTruthy();
  });

  test('the skeleton pulses when reduce motion is off', async () => {
    mockMotion(false);
    const spy = jest.spyOn(require('react-native').Animated, 'loop');
    await render(<SkeletonGroup><Bone /></SkeletonGroup>);
    await act(async () => {});
    expect(spy).toHaveBeenCalled();
  });

  test('the skeleton does not start its loop while reduce motion is on', async () => {
    mockMotion(true);
    const spy = jest.spyOn(require('react-native').Animated, 'loop');
    await render(<SkeletonGroup><Bone /></SkeletonGroup>);
    await act(async () => {});
    expect(spy).not.toHaveBeenCalled();
  });
});
