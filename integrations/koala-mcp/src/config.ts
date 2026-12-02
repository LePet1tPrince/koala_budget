import { homedir } from 'node:os';
import { join } from 'node:path';

/** Where the server talks to, and where it keeps the session token. Read from the environment. */
export interface Config {
  /** The Koala Budget site, no trailing slash: `http://localhost:8000` or the production URL. */
  baseUrl: string;
  /** `team_slug/book_slug`; when unset, the book `/api/me/` names as the default. */
  defaultBook: string | null;
  /** A session token given directly (a Claude Desktop extension's keychain field); wins over the token file. */
  envToken: string | null;
  /** The token store written by `koala-mcp login`. */
  tokenFile: string;
}

export function readConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const configHome = env.XDG_CONFIG_HOME || join(homedir(), '.config');
  return {
    baseUrl: (env.KOALA_BASE_URL || 'http://localhost:8000').replace(/\/+$/, ''),
    defaultBook: env.KOALA_BOOK?.trim() || null,
    envToken: env.KOALA_SESSION_TOKEN?.trim() || null,
    tokenFile: env.KOALA_TOKEN_FILE || join(configHome, 'koala-mcp', 'tokens.json'),
  };
}
