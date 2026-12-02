import { chmodSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

import type { Config } from './config.js';

/**
 * Session tokens by site: `{ "<base url>": { token, email, saved_at } }`.
 *
 * A token is the key of a Django session allauth signed the user into (the phone-app
 * path, `docs/api-guide.md`). It is as good as a signed-in browser, so the file is
 * the user's alone (0600, in a 0700 directory). The password is never stored.
 */
export interface StoredToken {
  token: string;
  email: string;
  saved_at: string;
}

type TokenStore = Record<string, StoredToken>;

function readStore(path: string): TokenStore {
  try {
    const parsed = JSON.parse(readFileSync(path, 'utf8'));
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function writeStore(path: string, store: TokenStore): void {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  writeFileSync(path, JSON.stringify(store, null, 2) + '\n', { mode: 0o600 });
  // `mode` applies only when the file is created; tighten one that already existed.
  chmodSync(path, 0o600);
}

export function loadToken(config: Config): string | null {
  if (config.envToken) return config.envToken;
  return readStore(config.tokenFile)[config.baseUrl]?.token ?? null;
}

export function saveToken(config: Config, token: string, email: string): void {
  const store = readStore(config.tokenFile);
  store[config.baseUrl] = { token, email, saved_at: new Date().toISOString() };
  writeStore(config.tokenFile, store);
}

export function forgetToken(config: Config): void {
  const store = readStore(config.tokenFile);
  if (!(config.baseUrl in store)) return;
  delete store[config.baseUrl];
  writeStore(config.tokenFile, store);
}
