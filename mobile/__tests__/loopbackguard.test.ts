// The Metro / Expo dev server listens on loopback only (Saif, Session 34).
// These tests call the guard function and read the scripts; they never start Expo, so a broken guard
// cannot open a tunnel or a LAN listener while the tests run.
// Same pattern as buildconfig.test.ts: no @types/node in this project.
declare const __dirname: string;
const fs = require('fs');
const path = require('path');
const { refusal, expoArgs } = require('../scripts/loopback-guard') as {
  refusal: (args: unknown) => string | null;
  expoArgs: (extra: string[], port?: number) => { args?: string[]; error?: string };
};

const root: string = path.join(__dirname, '..');
const read = (p: string): string => fs.readFileSync(path.join(root, p), 'utf8');

describe('loopback guard: what is refused', () => {
  const refused: string[][] = [
    ['--tunnel'],
    ['--lan'],
    ['--host', 'lan'],
    ['--host', 'tunnel'],
    ['--host=lan'],
    ['--host=tunnel'],
    ['--host'],
    ['--host', ''],
    ['--host', '0.0.0.0'],
    ['--host=192.168.1.5'],
    ['--TUNNEL'],
    ['--Host', 'LAN'],
    [' --tunnel '],
    ['--tunnel=true'],
    ['--clear', '--tunnel'],
    ['--android', '--host', 'lan'],
    ['--host', 'localhost', '--tunnel'],
  ];
  test.each(refused)('refuses %j', (...args) => {
    expect(refusal(args)).toEqual(expect.any(String));
    expect(expoArgs(args, 8081).error).toEqual(expect.any(String));
    expect(expoArgs(args, 8081).args).toBeUndefined();
  });
});

describe('loopback guard: what is allowed', () => {
  const allowed: string[][] = [[], ['--android'], ['--clear'], ['--port', '8082'], ['--host', 'localhost'], ['--host=localhost'], ['--HOST', 'LocalHost']];
  test.each(allowed)('allows %j', (...args) => {
    expect(refusal(args)).toBeNull();
  });

  test('a non-list never crashes it and is treated as no arguments', () => {
    expect(refusal(undefined)).toBeNull();
    expect(refusal('--tunnel')).toBeNull(); // not a list: ignored, because process.argv is always a list
  });

  test('--localhost is always in the built arguments, before anything the caller adds', () => {
    const built = expoArgs(['--android'], 8081).args!;
    expect(built.slice(0, 3)).toEqual(['expo', 'start', '--localhost']);
    expect(built).toContain('--android');
    expect(built.join(' ')).toContain('--port 8081');
    expect(expoArgs([]).args).toEqual(['expo', 'start', '--localhost']);
  });
});

describe('loopback guard: every dev entry point goes through it', () => {
  const pkg = JSON.parse(read('package.json')) as { scripts: Record<string, string> };

  test('npm start and npm run android use the guarded launcher, and no script names a network mode', () => {
    expect(pkg.scripts.start).toBe('node scripts/start-local.js');
    expect(pkg.scripts.android).toBe('node scripts/start-local.js --android');
    expect(pkg.scripts['dev:local']).toBe('node scripts/dev-local.js');
    for (const [name, cmd] of Object.entries(pkg.scripts)) {
      expect(`${name}: ${cmd}`).not.toMatch(/--tunnel|--lan\b|--host\b|0\.0\.0\.0/);
    }
    for (const [name, cmd] of Object.entries(pkg.scripts)) {
      expect(`${name}: ${cmd}`).not.toMatch(/expo start/); // no direct `expo start` left in package.json
    }
  });

  test.each(['scripts/start-local.js', 'scripts/dev-local.js'])('%s uses the guard and refuses before spawning', (file) => {
    const src = read(file)
      .split('\n')
      .filter((line: string) => !line.trim().startsWith('//')) // comments may name the refused flags
      .join('\n');
    expect(src).toMatch(/require\('\.\/loopback-guard'\)/);
    expect(src).toMatch(/expoArgs\(/);
    const gate = /if \(plan\.error\) \{[\s\S]*?process\.exit\(2\);/.exec(src); // the real refuse-and-exit branch
    expect(gate).not.toBeNull();
    expect(gate!.index).toBeLessThan(src.indexOf('spawn('));
    expect(src).not.toMatch(/--tunnel|--lan\b|0\.0\.0\.0/);
  });

  test('the guard itself keeps --localhost in the arguments it builds', () => {
    expect(read('scripts/loopback-guard.js')).toMatch(/'--localhost'/);
  });
});
