// Under a busy machine (the full suite running in parallel) the default 1 s wait for an async UI change is the only
// timing in these tests that can fail without a real bug. Waiting longer costs nothing when the change comes quickly.
import { configure } from '@testing-library/react-native';

configure({ asyncUtilTimeout: 4000 });

// The cold-start retry (lib/api.ts) is silenced for every suite: a test that scripts one failed GET expects exactly one failure.
// __tests__/api-wake.test.ts turns it back on for its own checks.
import { wakePolicy } from '@/lib/api';

wakePolicy.retries = 0;
wakePolicy.delayMs = 1;
