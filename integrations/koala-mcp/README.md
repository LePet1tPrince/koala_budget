# koala-mcp: Koala Budget for Claude

This lets Claude work in a Koala Budget book: import bank statements into the feed, create and update
accounts, groups and payees, categorize the Inbox, and read the reports. It is a Claude Code
plugin made of a local **MCP server** (`src/`) and three **skills** (`skills/`).

```
Claude Code ─ stdio (MCP) ─> koala-mcp (node dist/server.js) ─ HTTPS, X-Session-Token ─> Koala DRF API
```

| Piece | What it does |
|---|---|
| MCP server | 21 tools. Each one calls Koala's existing API through the generated `api-client`, and errors come back via `assets/javascript/api.js` (`apiJson`). It **never touches the database**, so every guard the web app has (period lock, reconciled lines, category rules, rule feedback, audit) applies as-is. |
| Skills | Procedure, not code. `koala-import`: inspect, then preview, then the user agrees, then import. `koala-categorize`: group by payee, propose with evidence, the user approves, then write. `koala-reports`: which report answers which question. |
| Plugin | `.claude-plugin/plugin.json` and `.mcp.json`: one install gives you the server, the skills and two settings (site, default book). |

## Set up (once)

From the repository root:

```bash
npm install
```

```bash
cd integrations/koala-mcp && npm install && npm run build
```

```bash
KOALA_BASE_URL=http://localhost:8000 node dist/server.js login
```

`login` asks for your email, password and, if MFA is on, your code. It keeps only the session token, in
`~/.config/koala-mcp/tokens.json` (mode 600), one per site. Run `login` again with your production URL to
add that site. `node dist/server.js logout` ends the session and deletes the token.

Install the plugin in Claude Code:

```bash
claude plugin marketplace add ./integrations
```

```bash
claude plugin install koala-budget@koala-budget-local
```

Then run `/plugin configure koala-budget@koala-budget-local` in Claude Code to set **Koala Budget site** (default
`http://localhost:8000`) and **Default book** (`team_slug/book_slug`; blank uses your default book), and
restart Claude Code. After a source change, run `npm run build` again.

Without the plugin (the server only, no skills):

```bash
claude mcp add koala -s user -e KOALA_BASE_URL=http://localhost:8000 -- node "$PWD/dist/server.js"
```

## Using it

Ask in plain words, for example:

- "Import ~/Downloads/chequing-nov.csv into my chequing account."
- "Categorize everything uncategorized from November. Show me the plan first."
- "How much did we spend on groceries this year, by month?"
- "Create an expense group Kids with categories Daycare and Activities."

Write tools (`import_bank_file`, `categorize`, `edit_transactions`, `create_*`, `update_account`,
`rename_payee`) are marked as writes, so Claude Code asks before each call unless you allow it. No tool
voids or deletes anything.

## Tools

| Area | Tools |
|---|---|
| Context | `list_books` |
| Bank data | `list_feed_accounts`, `inspect_bank_file`, `preview_bank_import`, `import_bank_file` |
| Accounts & payees | `get_chart_of_accounts`, `create_account`, `create_account_group`, `update_account`, `list_payees`, `create_payee`, `rename_payee` |
| Categorize | `list_feed_transactions`, `get_category_options`, `suggest_categories`, `categorize`, `edit_transactions` |
| Reports | `spending_report`, `net_worth_report`, `budget_month`, `account_activity` |

Endpoint behind each tool: `src/tools/*.ts`. Every tool takes an optional `book`.

Feed rows show an unsigned `amount` and a `direction` (`out` / `in`). In a bank file's single amount
column Koala reads **positive as money out**, so most bank exports need `invert_amounts`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `KOALA_BASE_URL` | `http://localhost:8000` | The site |
| `KOALA_BOOK` | the book `/api/me/` names | Default `team_slug/book_slug` |
| `KOALA_SESSION_TOKEN` | none | A token given directly; wins over the token file |
| `KOALA_TOKEN_FILE` | `~/.config/koala-mcp/tokens.json` | Where `login` keeps tokens |

## Why a session token and not an API key

Koala's book-data endpoints refuse API keys (`docs/api-guide.md`, "API keys"). A key's user is set inside
DRF, after the teams, books and audit middleware have run. A session token is resolved in
`SessionTokenMiddleware` first, so membership and audit rows name you. It is the phone app's sign-in
path, and it needs no backend change. The token stops working on sign-out, password change or session
expiry; a tool then says to run `login` again.

Making this a product feature (for every customer, and in claude.ai as a connector) needs scoped,
revocable credentials resolved in middleware, then OAuth for a remote `/mcp/` endpoint. Security log
S-WP10-11 and S-WP10-17 are the starting points.

## Development

```bash
npm run type-check
```

```bash
npm test
```

`npm test` runs unit tests with a mocked `fetch`: compaction, error mapping, login and MFA, and tool
calls over an in-memory MCP transport. The tests are bundled with esbuild, because the generated client is
TypeScript with no module type, which Node's loaders can't import. To try the tools by hand against a running
site:

```bash
npx @modelcontextprotocol/inspector node dist/server.js
```

The repo root's `tsconfig.json` excludes `integrations/`. This package type-checks with its own
config.
