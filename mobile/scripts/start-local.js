// `npm start` and `npm run android`: Metro on the loopback address only, with the loopback guard in front.
// Extra arguments are passed on (`npm start -- --clear`); --tunnel, --lan and any --host but localhost are refused.
'use strict';
const { spawn } = require('node:child_process');
const { expoArgs } = require('./loopback-guard');

const plan = expoArgs(process.argv.slice(2));
if (plan.error) {
  console.error(`Refusing to start: ${plan.error}`);
  process.exit(2);
}
const child = spawn('npx', plan.args, { stdio: 'inherit', shell: true });
child.on('exit', (code) => process.exit(code ?? 0));
