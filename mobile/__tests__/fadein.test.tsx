import { AccessibilityInfo, Animated, Text } from 'react-native';
import { act, render, screen } from '@testing-library/react-native';
import { FadeIn } from '@/components/FadeIn';
import { forgetMotionAnswerForTests, useReduceMotion } from '@/lib/motion';

function Learn() {
  useReduceMotion();
  return null;
}
/** Let the phone answer, the way it has by the time any real screen opens. */
async function phoneSays(reduce: boolean) {
  jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(reduce);
  jest.spyOn(AccessibilityInfo, 'addEventListener').mockImplementation((() => ({ remove: () => {} })) as never);
  const r = await render(<Learn />);
  await act(async () => {});
  await r.unmount();
}

function opacityOfFade(): number {
  const st = screen.getByTestId('fade-in').props.style;
  const flat = Object.assign({}, ...[st].flat(3));
  const o = flat.opacity;
  return typeof o === 'number' ? o : o.__getValue();
}

beforeAll(async () => {
  await render(<FadeIn><Text>warm</Text></FadeIn>); // module compile (M8.1)
});
beforeEach(() => forgetMotionAnswerForTests());
afterEach(() => jest.restoreAllMocks());

describe('FadeIn', () => {
  test('always shows its content', async () => {
    await phoneSays(false);
    await render(<FadeIn><Text>Hello</Text></FadeIn>);
    expect(screen.getByText('Hello')).toBeTruthy();
  });

  test('with reduce motion on, nothing is animated', async () => {
    await phoneSays(true);
    const spy = jest.spyOn(Animated, 'timing');
    await render(<FadeIn><Text>Hello</Text></FadeIn>);
    expect(spy).not.toHaveBeenCalled();
    expect(opacityOfFade()).toBe(1); // still, but fully visible: never stuck at 0
  });

  test('before the phone has answered, nothing is animated either', async () => {
    const spy = jest.spyOn(Animated, 'timing');
    await render(<FadeIn><Text>Hello</Text></FadeIn>);
    expect(spy).not.toHaveBeenCalled();
  });

  test('with motion allowed it plays once, 220 ms, and re-rendering does not replay it', async () => {
    await phoneSays(false);
    const spy = jest.spyOn(Animated, 'timing');
    const { rerender } = await render(<FadeIn><Text>Hello</Text></FadeIn>);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.calls[0][1]).toMatchObject({ toValue: 1, duration: 220, delay: 0 });
    await rerender(<FadeIn><Text>Hello again</Text></FadeIn>);
    expect(spy).toHaveBeenCalledTimes(1);
  });

  test('a list staggers by 40 ms per item and never waits more than 240 ms', async () => {
    await phoneSays(false);
    const spy = jest.spyOn(Animated, 'timing');
    await render(
      <>
        {[0, 2, 5, 40].map((i) => (
          <FadeIn key={i} index={i}><Text>{`row ${i}`}</Text></FadeIn>
        ))}
      </>,
    );
    expect(spy.mock.calls.map((c) => (c[1] as { delay: number }).delay)).toEqual([0, 80, 200, 240]);
  });
});
