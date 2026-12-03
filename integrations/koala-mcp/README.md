# koala-mcp: Koala Budget for Claude

This lets Claude work in a Koala Budget book: import bank statements into the feed, create and update
accounts, groups and payees, categorize the Inbox, and read the reports. It is a local **MCP
server** (`src/`) and four **skills** (`skills/`), packaged two ways: a Claude Code plugin, and a Claude
Desktop extension (`.mcpb`) that serves the skills as prompts.

```
Claude Code / Desktop ─ stdio (MCP) ─> koala-mcp (node dist/server.js) ─ HTTPS, X-Session-Token ─> Koala DRF API
```

| Piece | What it does |
|---|---|
| MCP server | 24 tools. Each one calls Koala's existing API through the generated `api-client`, and errors come back via `assets/javascript/api.js` (`apiJson`). It **never touches the database**, so every guard the web app has (period lock, reconciled lines, category rules, rule feedback, audit) applies as-is. |
| Skills | Procedure, not code. `koala-import`: inspect, then preview, then the user agrees, then import. `koala-transfers`: list duplicate transfers, the user picks, then Koala's Match keeps one leg and voids the other. `koala-categorize`: group by payee, propose with evidence, the user approves, then write. `koala-reports`: which report answers which question. |
| Plugin | `.claude-plugin/plugin.json` and `.mcp.json`: one install gives you the server, the skills and two settings (site, default book). |
| Extension | `mcpb/manifest.json`, packed by `npm run build:mcpb`: the server, the skills as MCP prompts (`src/prompts.ts`), the same two settings. |

## Set up with the Docker stack

The server runs on your computer, not in a container, and talks to Koala at `http://localhost:8000`
(the `web` service's published port). It needs nothing from the repository root's `node_modules`, which
Docker keeps in the `vite` container's volume.

1. **Start Koala.** From the repository root, `make start-bg`. Check the API answers:

   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/me/
   ```

   `403` is right (reachable, not signed in). `000` means the stack is not up.

2. **Get this code.** It is on branch `claude/admiring-ramanujan-r5c3lc`. It changes no Python, so the
   running containers need no rebuild.

   ```bash
   git fetch origin claude/admiring-ramanujan-r5c3lc
   ```

   ```bash
   git switch claude/admiring-ramanujan-r5c3lc
   ```

3. **Node 20 or later on your computer** (`node --version`). You need it for `login` and for Claude Code,
   which starts `node dist/server.js`. Claude Desktop runs the extension on its own Node.

4. **Build.** Either on your computer:

   ```bash
   cd integrations/koala-mcp && npm ci && npm run build && npm run build:mcpb
   ```

   or in the `vite` container (Node 22), if you would rather not install packages on your computer:

   ```bash
   docker compose run --rm --no-deps vite bash -c "cd integrations/koala-mcp && npm ci && npm run build && npm run build:mcpb"
   ```

   Either way you get `dist/server.js` (Claude Code, `login`) and `dist/koala-budget.mcpb` (Claude
   Desktop). Both are plain JavaScript and run on any OS. The container route leaves Linux packages in
   `integrations/koala-mcp/node_modules`: to build on a Mac or Windows computer later, delete that folder
   and run `npm ci` there first.

5. **Sign in to your local Koala.** Use the email and password of a user on the Docker site (sign up at
   `http://localhost:8000` if you have none):

   ```bash
   cd integrations/koala-mcp && node dist/server.js login
   ```

   It asks for your email, password and, if MFA is on, your code. It keeps only the session token, in
   `~/.config/koala-mcp/tokens.json` (mode 600), one per site.

   If it says the email must be verified (`verify_email`): the confirmation link is in
   `docker compose logs web` (the dev email backend prints mail), or mark the address verified, then run
   `login` again:

   ```bash
   docker compose exec web python manage.py shell -c "from allauth.account.models import EmailAddress; EmailAddress.objects.filter(email='YOU@EXAMPLE.COM').update(verified=True)"
   ```

6. **Claude Code.** From the repository root:

   ```bash
   claude plugin marketplace add ./integrations
   ```

   ```bash
   claude plugin install koala-budget@koala-budget-local
   ```

   Then run `/plugin configure koala-budget@koala-budget-local` in Claude Code: **Koala Budget site**
   `http://localhost:8000`, **Default book** `team_slug/book_slug` or blank for your default book. Restart
   Claude Code. `claude mcp list` should show `plugin:koala-budget:koala … ✓ Connected`.

7. **Claude Desktop.** See the next section.

After a source change, run `npm run build` (and `npm run build:mcpb`) again. Against production, run
`KOALA_BASE_URL=https://your-site node dist/server.js login` once and set the site in the plugin or
extension settings.

Without the plugin (the server only, no skills):

```bash
claude mcp add koala -s user -e KOALA_BASE_URL=http://localhost:8000 -- node "$PWD/dist/server.js"
```

### Windows with WSL

Run the build, `login` for Claude Code, and Claude Code itself inside WSL, with **Linux** Node and npm.
WSL appends Windows' `PATH`, so without a Linux `npm` the shell runs Windows' npm on the
`\\wsl.localhost\…` path, and esbuild's install fails with `UNC paths are not supported` and
`Cannot find module 'C:\Windows\install.js'`. Check which one wins:

```bash
which -a node npm
```

Nothing under `/mnt/c/` may come first. If it does, install Node 22 in WSL with nvm (per user, no sudo,
includes npm, and goes first on `PATH`):

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
```

```bash
source ~/.nvm/nvm.sh && nvm install 22 && hash -r
```

Run `which -a node npm` again: both should now start with `~/.nvm/`. Then build again from a clean folder
(this removes what Windows npm left behind):

```bash
rm -rf node_modules && npm ci && npm run build && npm run build:mcpb
```

Claude Desktop runs on Windows, so it reads the token from `%USERPROFILE%\.config\koala-mcp\tokens.json`,
not from WSL's home. Sign in once more from PowerShell with Windows Node (the built `dist/server.js` is
self-contained, so the WSL path works):

```powershell
node \\wsl.localhost\Ubuntu\home\YOU\path\to\koala_budget\integrations\koala-mcp\dist\server.js login
```

Check first that Windows reaches the site. This should print `403`:

```powershell
curl.exe -s -o NUL -w "%{http_code}" http://localhost:8000/api/me/
```

Copy `dist/koala-budget.mcpb` to a Windows folder (e.g. `cp dist/koala-budget.mcpb /mnt/c/Users/YOU/Downloads/`)
and open it from there.

## Claude Desktop

`npm run build:mcpb` packs `mcpb/` into `dist/koala-budget.mcpb`: `manifest.json`, `server/index.js` (the
same server bundled as CommonJS, no `node_modules`) and `icon.png`.

1. Sign in once in a terminal (step 5 above). The extension reads the same token file, so it has no
   password field. To sign out: `node dist/server.js logout`.
2. In Claude Desktop: **Settings → Desktop app → Manage** (next to Extensions; older layout: **Settings →
   Extensions**) **→ Advanced settings → Extension Developer → Install Extension…**, choose
   `koala-budget.mcpb`, then **Install**. Double-clicking the file also opens the install dialog. Dragging
   it into a chat only attaches it. No Extensions page or button: update Claude Desktop; on a Team or
   Enterprise plan an owner may have turned extensions off.
3. Settings: **Koala Budget site** (`http://localhost:8000` for Docker), **Book** (`team_slug/book_slug`, or
   empty for your default book).
4. In a chat: "List my Koala books." The four skills are **prompts** in the chat's + menu:
   `koala-import`, `koala-transfers`, `koala-categorize`, `koala-reports`.
5. Bank files: attach a CSV to the chat and ask to import it; Claude passes its text as `content`. An
   Excel file needs its path on your computer (`path`).

If a tool says you are not signed in: the token file lives under `~/.config/koala-mcp/`, or
`$XDG_CONFIG_HOME/koala-mcp/` when that variable is set in your terminal. Claude Desktop starts without your
shell's variables, so sign in from a terminal where `XDG_CONFIG_HOME` is unset. On Windows, sign in from PowerShell, not
WSL (see "Windows with WSL").

## Using it

Ask in plain words, for example:

- "Import ~/Downloads/chequing-nov.csv into my chequing account." (or attach the CSV in Claude Desktop)
- "Match my duplicate transfers."
- "Categorize everything uncategorized from November. Show me the plan first."
- "How much did we spend on groceries this year, by month?"
- "Create an expense group Kids with categories Daycare and Activities."

Write tools (`import_bank_file`, `categorize`, `edit_transactions`, `create_*`, `update_account`,
`rename_payee`, `match_transfers`, `dismiss_transfer_matches`) are marked as writes, so Claude asks before
each call unless you allow it. Only `match_transfers` voids anything: the duplicate leg of a transfer, as
the Inbox's Match does (Koala picks which leg; the Inbox's Voided view can restore it). No tool deletes.

## Tools

| Area | Tools |
|---|---|
| Context | `list_books` |
| Bank data | `list_feed_accounts`, `inspect_bank_file`, `preview_bank_import`, `import_bank_file` |
| Accounts & payees | `get_chart_of_accounts`, `create_account`, `create_account_group`, `update_account`, `list_payees`, `create_payee`, `rename_payee` |
| Transfers | `list_transfer_matches`, `match_transfers`, `dismiss_transfer_matches` |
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

A value that is still an unexpanded `${user_config.…}` placeholder (an empty optional setting) counts as
unset.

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

`npm test` runs unit tests with a mocked `fetch`: compaction, error mapping, login and MFA, tool calls
over an in-memory MCP transport, the prompts, and that `mcpb/manifest.json` lists exactly the server's
tools (add a tool there when you add one to the server). The tests are bundled with esbuild, because the generated client is
TypeScript with no module type, which Node's loaders can't import. To try the tools by hand against a running
site:

```bash
npx @modelcontextprotocol/inspector node dist/server.js
```

The repo root's `tsconfig.json` excludes `integrations/`. This package type-checks with its own
config.
