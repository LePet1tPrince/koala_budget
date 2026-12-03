import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';

import { readConfig, type Config } from './config.js';
import { Koala } from './koala.js';
import { login, logout, terminalPrompts } from './login.js';
import { registerPrompts } from './prompts.js';
import { registerAccountTools } from './tools/accounts.js';
import { registerCategorizeTools } from './tools/categorize.js';
import { registerContextTools } from './tools/context.js';
import { registerFeedTools } from './tools/feed.js';
import { registerReportTools } from './tools/reports.js';
import { registerTransferTools } from './tools/transfers.js';

/** Stamped from package.json by `build.mjs`. */
declare const __VERSION__: string;
const VERSION = typeof __VERSION__ === 'string' ? __VERSION__ : '0.0.0';

export const INSTRUCTIONS = `Koala Budget: double-entry personal finance. These tools act in one "book" through Koala's API, as the signed-in user.
- Every tool takes an optional \`book\` ("team_slug/book_slug"); list_books shows them and the default.
- Feed rows show an unsigned \`amount\` with \`direction\` "out" (money leaving the account) or "in". In a bank file's single amount column Koala reads POSITIVE as money OUT: most banks write purchases negative, so set invert_amounts for those.
- Imports: inspect_bank_file, then preview_bank_import, show the user the counts, then import_bank_file only once they agree.
- Duplicate transfers (one transfer reported by both banks): list_transfer_matches, show the pairs, then match_transfers once the user agrees; Koala decides which leg is kept. Do this before categorizing.
- Categorizing: list_feed_transactions, get_category_options and suggest_categories, propose a plan grouped by payee, then categorize once per category after the user approves.
- Koala refuses writes in a closed period or on reconciled rows; relay its message, don't work around it.`;

export function buildServer(config: Config, fetchApi?: typeof fetch): McpServer {
  const koala = new Koala(config, fetchApi);
  const server = new McpServer({ name: 'koala-budget', version: VERSION }, { instructions: INSTRUCTIONS });
  registerContextTools(server, koala);
  registerFeedTools(server, koala);
  registerCategorizeTools(server, koala);
  registerTransferTools(server, koala);
  registerAccountTools(server, koala);
  registerReportTools(server, koala);
  registerPrompts(server);
  return server;
}

const USAGE = `koala-mcp: Koala Budget for Claude (MCP over stdio)

  koala-mcp            Run the MCP server (Claude starts this; it speaks on stdin/stdout)
  koala-mcp login      Sign in and save a session token
  koala-mcp logout     End the session and forget the token

Environment: KOALA_BASE_URL (default http://localhost:8000), KOALA_BOOK ("team_slug/book_slug"),
KOALA_SESSION_TOKEN (instead of the saved token), KOALA_TOKEN_FILE (default ~/.config/koala-mcp/tokens.json).`;

export async function main(argv: string[]): Promise<void> {
  const config = readConfig();
  const command = argv[0];
  if (command === 'login' || command === 'logout') {
    const prompts = terminalPrompts();
    try {
      await (command === 'login' ? login : logout)(config, prompts);
    } finally {
      prompts.close?.();
    }
  } else if (command === '--help' || command === '-h' || command === 'help') {
    console.log(USAGE);
  } else if (command === undefined || command === 'serve') {
    // stdout carries the protocol: anything else goes to stderr.
    await buildServer(config).connect(new StdioServerTransport());
    console.error(`koala-mcp: serving ${config.baseUrl}`);
  } else {
    console.error(USAGE);
    process.exitCode = 2;
  }
}
