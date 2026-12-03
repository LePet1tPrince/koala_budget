import { createInterface } from 'node:readline';

import type { Config } from './config.js';
import { forgetToken, loadToken, saveToken } from './tokens.js';

/**
 * Sign in the way the phone app does (allauth headless, `app` client) and keep
 * the session token, never the password. These are allauth's own endpoints,
 * outside Koala's OpenAPI schema, so they are plain `fetch` calls rather than
 * `api-client` ones.
 *
 * An account with MFA gets a 401 whose pending flow is `mfa_authenticate`; the
 * code goes to `auth/2fa/authenticate` with the pending session's token.
 */

const HEADLESS = '/_allauth/app/v1';

export interface Prompts {
  ask(question: string): Promise<string>;
  askHidden(question: string): Promise<string>;
  say(message: string): void;
  close?(): void;
}

interface AllauthAnswer {
  status: number;
  body: any;
}

async function post(
  config: Config,
  path: string,
  payload: object,
  token: string | null,
  fetchApi: typeof fetch,
): Promise<AllauthAnswer> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json', Accept: 'application/json' };
  if (token) headers['X-Session-Token'] = token;
  const response = await fetchApi(`${config.baseUrl}${HEADLESS}${path}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });
  return { status: response.status, body: await response.json().catch(() => ({})) };
}

function pendingFlow(body: any): string | null {
  const flow = (body?.data?.flows || []).find((f: any) => f.is_pending);
  return flow?.id ?? null;
}

function failure(answer: AllauthAnswer): Error {
  const reason = answer.body?.errors?.map((e: any) => e.message).join(' ') || `The server answered ${answer.status}.`;
  return new Error(`Sign-in failed: ${reason}`);
}

export async function login(config: Config, prompts: Prompts, fetchApi: typeof fetch = fetch): Promise<string> {
  prompts.say(`Signing in to ${config.baseUrl}`);
  const email = (await prompts.ask('Email: ')).trim();
  const password = await prompts.askHidden('Password: ');
  let answer = await post(config, '/auth/login', { email, password }, null, fetchApi);

  if (answer.status === 401 && pendingFlow(answer.body) === 'mfa_authenticate') {
    const code = (await prompts.ask('Authenticator or recovery code: ')).trim();
    answer = await post(config, '/auth/2fa/authenticate', { code }, answer.body?.meta?.session_token ?? null, fetchApi);
  }

  const token = answer.body?.meta?.session_token;
  if (answer.status !== 200 || !answer.body?.meta?.is_authenticated || !token) {
    const pending = pendingFlow(answer.body);
    if (answer.status === 401 && pending) {
      throw new Error(
        `Sign-in needs a step this tool cannot do here (${pending}); finish it in the web app, then retry.`,
      );
    }
    throw failure(answer);
  }
  saveToken(config, token, email);
  prompts.say(`Signed in as ${email}. The session token is saved in ${config.tokenFile}.`);
  return token;
}

/** End the session on the server (allauth answers 401: signed out) and forget the token. */
export async function logout(config: Config, prompts: Prompts, fetchApi: typeof fetch = fetch): Promise<void> {
  const token = loadToken(config);
  if (token && !config.envToken) {
    await fetchApi(`${config.baseUrl}${HEADLESS}/auth/session`, {
      method: 'DELETE',
      headers: { 'X-Session-Token': token, Accept: 'application/json' },
    }).catch((): undefined => undefined);
  }
  forgetToken(config);
  prompts.say(`Signed out of ${config.baseUrl}.`);
}

/**
 * Terminal prompts; the password is read without echo. Lines are read through one
 * buffered iterator, so input that arrives before its prompt (a paste, a pipe) is
 * not lost.
 */
export function terminalPrompts(): Prompts {
  const rl = createInterface({ input: process.stdin, output: process.stdout, terminal: Boolean(process.stdin.isTTY) });
  const lines = rl[Symbol.asyncIterator]();
  let muted = false;
  const write = (rl as any)._writeToOutput?.bind(rl);
  (rl as any)._writeToOutput = (chunk: string): void => {
    if (!muted) write?.(chunk);
  };
  const question = async (text: string, hidden: boolean): Promise<string> => {
    rl.setPrompt(text);
    process.stdout.write(text);
    muted = hidden;
    const { value, done } = await lines.next();
    muted = false;
    if (hidden) process.stdout.write('\n');
    if (done) throw new Error('Sign-in cancelled: no input.');
    return value;
  };
  return {
    ask: (text) => question(text, false),
    askHidden: (text) => question(text, true),
    say: (message) => console.log(message),
    close: () => rl.close(),
  };
}
