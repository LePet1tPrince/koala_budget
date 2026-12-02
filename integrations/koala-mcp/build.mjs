// Bundle the server into one file, `dist/server.js`, that `node` runs with no install step:
// the MCP SDK, zod, the generated `api-client` and the web app's `assets/javascript/api.js`
// are all inlined. `api-client` and `js-cookie` (imported by api.js) resolve from the repo
// root's node_modules, so run `npm install` there first.
//
// `node build.mjs --tests` bundles `test/*.test.ts` the same way into `dist-test/`, for
// `node --test` (the generated client is TypeScript source with no module type, which
// Node's own loaders can't import).
import { readdirSync } from 'node:fs';

import { build } from 'esbuild';

const tests = process.argv.includes('--tests');

const common = {
  bundle: true,
  platform: 'node',
  target: 'node20',
  format: 'esm',
  // Some bundled CommonJS dependencies call require() for Node built-ins.
  banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url);" },
  logLevel: tests ? 'warning' : 'info',
};

if (tests) {
  await build({
    ...common,
    entryPoints: readdirSync('test')
      .filter((name) => name.endsWith('.test.ts'))
      .map((name) => `test/${name}`),
    outdir: 'dist-test',
    outExtension: { '.js': '.mjs' },
  });
} else {
  await build({ ...common, entryPoints: ['src/main.ts'], outfile: 'dist/server.js' });
}
