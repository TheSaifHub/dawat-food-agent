// One place that answers "should this animate?". Every animation in the app asks here, so the system's
// "reduce motion" / "remove animations" setting is respected everywhere (M8.9).

import { useEffect, useState } from 'react';
import { AccessibilityInfo } from 'react-native';

// The phone's last answer. Until it has answered we assume "reduce" (nothing moves), so nobody who turned motion off
// sees a flash of it. The answer is fetched when this file loads, long before a screen needs it.
let known: boolean | null = null;

function ask(): void {
  void AccessibilityInfo.isReduceMotionEnabled()
    .then((v) => {
      known = v;
    })
    .catch(() => {});
}
ask();

/** The answer right now, for code that decides once (such as a fade that plays when a card first appears). */
export function reduceMotionNow(): boolean {
  return known ?? true;
}

/** Tests only: forget the answer, as if the app had just started. */
export function forgetMotionAnswerForTests(): void {
  known = null;
}

/** True when the person asked the phone for less motion. It follows the setting live. */
export function useReduceMotion(): boolean {
  const [reduce, setReduce] = useState(known ?? true);
  useEffect(() => {
    let live = true;
    void AccessibilityInfo.isReduceMotionEnabled().then((v) => {
      known = v;
      if (live) setReduce(v);
    });
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', (v) => {
      known = v;
      if (live) setReduce(v);
    });
    return () => {
      live = false;
      sub.remove();
    };
  }, []);
  return reduce;
}
