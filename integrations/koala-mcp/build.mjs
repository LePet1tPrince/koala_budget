// Builds the server. Self-contained: nothing is needed from the repo root's node_modules, which a
// Docker setup keeps in the `vite` container's volume, not on the host.
//
//   node build.mjs           `dist/server.js` (ESM) for Claude Code and the `login` command.
//   node build.mjs --tests   `test/*.test.ts` into `dist-test/`, for `node --test`.
//   node build.mjs --mcpb    `dist/koala-budget.mcpb` for Claude Desktop (CommonJS server, icon, manifest).
//
// Everything is bundled: the MCP SDK, zod, the generated `api-client` (TypeScript source with no
// module type, which Node's own loaders can't import) and the web app's `assets/javascript/api.js`.
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '../..');
const { version } = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8'));
const mode = process.argv.includes('--tests') ? 'tests' : process.argv.includes('--mcpb') ? 'mcpb' : 'server';

const common = {
  absWorkingDir: here,
  bundle: true,
  platform: 'node',
  target: 'node20',
  alias: { 'api-client': join(repo, 'api-client/index.ts') },
  // `api.js` lives outside this package; its `js-cookie` import resolves from here.
  nodePaths: [join(here, 'node_modules')],
  // The skills' SKILL.md files are served as MCP prompts (`src/prompts.ts`).
  loader: { '.md': 'text' },
  define: { __VERSION__: JSON.stringify(version) },
  logLevel: mode === 'tests' ? 'warning' : 'info',
};

const esm = {
  ...common,
  format: 'esm',
  // Some bundled CommonJS dependencies call require() for Node built-ins.
  banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url);" },
};

if (mode === 'tests') {
  await build({
    ...esm,
    entryPoints: readdirSync(join(here, 'test'))
      .filter((name) => name.endsWith('.test.ts'))
      .map((name) => `test/${name}`),
    outdir: 'dist-test',
    outExtension: { '.js': '.mjs' },
  });
} else if (mode === 'server') {
  await build({ ...esm, entryPoints: ['src/main.ts'], outfile: 'dist/server.js' });
} else {
  // Claude Desktop runs `server/index.js` with its own Node. CommonJS needs no package.json beside it.
  const bundle = join(here, 'mcpb');
  await build({ ...common, format: 'cjs', entryPoints: ['src/main.ts'], outfile: join(bundle, 'server/index.js') });
  copyFileSync(join(repo, 'static/images/favicons/android-chrome-512x512.png'), join(bundle, 'icon.png'));

  const manifestPath = join(bundle, 'manifest.json');
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
  if (manifest.version !== version) {
    manifest.version = version;
    writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');
  }

  const mcpb = join(here, 'node_modules/.bin/mcpb');
  mkdirSync(join(here, 'dist'), { recursive: true });
  execFileSync(mcpb, ['validate', bundle], { stdio: 'inherit' });
  execFileSync(mcpb, ['pack', bundle, join(here, 'dist/koala-budget.mcpb')], { stdio: 'inherit' });
}
