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

/**
 * A variable's value, or null when it is blank or still an unexpanded placeholder: a Claude
 * Desktop or plugin setting left empty may arrive as the literal `${user_config.book}`.
 */
function setting(value: string | undefined): string | null {
  const trimmed = value?.trim();
  if (!trimmed || /^\$\{[^}]*\}$/.test(trimmed)) return null;
  return trimmed;
}

export function readConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const configHome = setting(env.XDG_CONFIG_HOME) || join(homedir(), '.config');
  return {
    baseUrl: (setting(env.KOALA_BASE_URL) || 'http://localhost:8000').replace(/\/+$/, ''),
    defaultBook: setting(env.KOALA_BOOK),
    envToken: setting(env.KOALA_SESSION_TOKEN),
    tokenFile: setting(env.KOALA_TOKEN_FILE) || join(configHome, 'koala-mcp', 'tokens.json'),
  };
}
