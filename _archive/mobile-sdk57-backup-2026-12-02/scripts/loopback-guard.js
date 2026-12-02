// Local development only: the Metro / Expo dev server must listen on loopback (127.0.0.1), never on the network
// (Saif, Session 34; docs/MOBILE_DEVICE_SETUP.md). The phone reaches it over USB with `adb reverse`.
//
// `refusal(args)` looks at the extra arguments given to a dev script and returns the reason to refuse, or null.
// Refused: --tunnel, --lan, and --host with anything but "localhost" (also --host=lan, --host tunnel, a missing value).
// `expoArgs(extra, port)` builds the full `expo start` arguments with --localhost always present.
//
// This guard only covers launches that go through our scripts (npm start / android / dev:local). It cannot stop
// someone typing a bare `npx expo start` in a terminal; the Claude Code guard hook covers Claude's own commands.
'use strict';

const REFUSED_FLAGS = ['--tunnel', '--lan'];

function refusal(args) {
  const list = Array.isArray(args) ? args.map((a) => String(a)) : [];
  for (let i = 0; i < list.length; i += 1) {
    const arg = list[i].trim().toLowerCase();
    const name = arg.split('=')[0];
    if (REFUSED_FLAGS.includes(name)) {
      return `${name} would put the dev server on the network. The dev server listens on loopback only.`;
    }
    if (name === '--host') {
      const value = arg.includes('=') ? arg.slice(arg.indexOf('=') + 1) : String(list[i + 1] ?? '').trim().toLowerCase();
      if (value !== 'localhost') {
        return `--host ${value || '(missing)'} would put the dev server on the network. Only --host localhost is allowed.`;
      }
    }
  }
  return null;
}

function expoArgs(extra, port) {
  const reason = refusal(extra);
  if (reason) return { error: reason };
  const portArgs = port ? ['--port', String(port)] : [];
  return { args: ['expo', 'start', '--localhost', ...portArgs, ...extra] };
}

module.exports = { refusal, expoArgs };
