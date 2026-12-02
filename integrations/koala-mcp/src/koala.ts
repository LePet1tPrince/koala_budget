import { ApiApi, Configuration, type ApiResponse, type FetchAPI } from 'api-client';

import { apiJson } from '../../../assets/javascript/api.js';
import type { Config } from './config.js';
import { loadToken } from './tokens.js';

/** A failure worth showing as it is: the tool returns its message to Claude. */
export class KoalaError extends Error {
  constructor(
    message: string,
    public status?: number,
  ) {
    super(message);
  }
}

export interface Book {
  teamSlug: string;
  bookSlug: string;
}

/** The generated client's per-book parameters, as every book endpoint takes them. */
export type BookParams = Book;

/**
 * One Koala Budget site, signed in with the token `koala-mcp login` stored.
 *
 * Every call goes through the generated `api-client` and the web app's own
 * `apiJson` (`assets/javascript/api.js`), so tools see the API's JSON as sent
 * (snake_case keys, decimal strings) and the server's own error messages. Nothing
 * here touches the database: the API's guards (period lock, reconciled lines,
 * category rules, audit) apply exactly as they do in the web app.
 */
export class Koala {
  private me: any = null;

  constructor(
    readonly config: Config,
    private readonly fetchApi?: FetchAPI,
  ) {}

  /** A generated API class, configured with the current token (re-read each call, so a fresh login applies at once). */
  api<T>(ApiClass: new (configuration: Configuration) => T): T {
    const token = loadToken(this.config);
    if (!token) {
      throw new KoalaError(
        `Not signed in to ${this.config.baseUrl}. Run \`koala-mcp login\` in a terminal, then retry.`,
        401,
      );
    }
    return new ApiClass(
      new Configuration({
        basePath: this.config.baseUrl,
        headers: { 'X-Session-Token': token },
        fetchApi: this.fetchApi,
      }),
    );
  }

  /** Await a `...Raw()` call and return its JSON body, turning a failure into a `KoalaError` Claude can relay. */
  async call<T = any>(request: Promise<ApiResponse<unknown>>): Promise<T> {
    try {
      return (await apiJson(request)) as T;
    } catch (error: any) {
      throw this.explain(error);
    }
  }

  private explain(error: any): KoalaError {
    const status: number | undefined = error?.status;
    if (status === 401) {
      return new KoalaError(
        `The saved session for ${this.config.baseUrl} no longer works (signed out, expired, or the password ` +
          'changed). Run `koala-mcp login` in a terminal, then retry.',
        401,
      );
    }
    if (status === undefined) {
      // A `FetchError` (nothing answered) or a bug: say which site, and the innermost cause (ECONNREFUSED, ENOTFOUND).
      let cause = error;
      while (cause?.cause) cause = cause.cause;
      const reason = cause?.code || cause?.message || String(cause);
      return new KoalaError(
        `Could not reach ${this.config.baseUrl}: ${reason}. Is KOALA_BASE_URL right and the site up?`,
      );
    }
    let message: string = error.message;
    if (status === 404) message += ' Check `book` (list_books) and the ids given.';
    const refused = error.payload?.refused;
    if (Array.isArray(refused) && refused.length > 1) {
      const ids = refused.map((row: any) => row.id).filter((id: unknown) => id != null);
      message += ` (${refused.length} rows refused${ids.length ? `: ${ids.join(', ')}` : ''}; nothing was changed)`;
    }
    return new KoalaError(message, status);
  }

  /** `GET /api/me/`: the user, their teams and books, and the default book. Cached for the process. */
  async whoAmI(refresh = false): Promise<any> {
    if (!this.me || refresh) {
      this.me = await this.call(this.api(ApiApi).meRetrieveRaw());
    }
    return this.me;
  }

  /**
   * The book a tool acts on: `ref` (`team_slug/book_slug`), else `KOALA_BOOK`, else
   * the book the web app would open (`/api/me/`'s `default`).
   */
  async book(ref?: string | null): Promise<BookParams> {
    const chosen = ref?.trim() || this.config.defaultBook;
    if (chosen) return parseBookRef(chosen);
    const me = await this.whoAmI();
    if (!me?.default?.team || !me.default.book) {
      throw new KoalaError('No default book. Call list_books and pass `book` as "team_slug/book_slug".');
    }
    return { teamSlug: me.default.team, bookSlug: me.default.book };
  }
}

export function parseBookRef(ref: string): Book {
  const match = /^([\w-]+)\/([\w-]+)$/.exec(ref.trim());
  if (!match) {
    throw new KoalaError(`"${ref}" is not a book. Use "team_slug/book_slug", as list_books shows it.`);
  }
  return { teamSlug: match[1], bookSlug: match[2] };
}
