import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';

import { feedRow, pickers, transferPair } from '../src/compact.js';
import { readConfig, type Config } from '../src/config.js';
import { Koala, KoalaError, parseBookRef } from '../src/koala.js';
import { login, type Prompts } from '../src/login.js';
import { SKILL_PROMPTS } from '../src/prompts.js';
import { ok } from '../src/result.js';
import { buildServer } from '../src/server.js';
import { summarizePreview } from '../src/tools/feed.js';
import { loadToken, saveToken } from '../src/tokens.js';

/** A file of this package; the tests run from `test/` (tsc) and `dist-test/` (node --test), both one level down. */
const packageFile = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');

function config(overrides: Partial<Config> = {}): Config {
  const dir = mkdtempSync(join(tmpdir(), 'koala-mcp-'));
  return { ...readConfig({}), tokenFile: join(dir, 'sub', 'tokens.json'), ...overrides };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

/** A `fetch` that answers by URL path, and records what was asked. */
function fakeFetch(routes: Record<string, (init: RequestInit) => Response>) {
  const calls: { path: string; init: RequestInit }[] = [];
  const fetchApi = (async (url: string, init: RequestInit = {}) => {
    const path = new URL(url).pathname;
    calls.push({ path, init });
    const route = routes[path];
    if (!route) return json(404, { detail: 'Not found.' });
    return route(init);
  }) as typeof fetch;
  return { fetchApi, calls };
}

describe('tokens', () => {
  it('stores a token per site, readable only by the user', () => {
    const cfg = config();
    saveToken(cfg, 'tok-1', 'me@example.com');
    assert.equal(loadToken(cfg), 'tok-1');
    assert.equal(statSync(cfg.tokenFile).mode & 0o777, 0o600);
    assert.equal(loadToken({ ...cfg, baseUrl: 'https://other.example' }), null);
  });

  it('treats an unexpanded ${user_config.*} placeholder as unset', () => {
    const cfg = readConfig({ KOALA_BASE_URL: '${user_config.base_url}', KOALA_BOOK: ' ${user_config.book} ' });
    assert.equal(cfg.baseUrl, 'http://localhost:8000');
    assert.equal(cfg.defaultBook, null);
    assert.equal(readConfig({ KOALA_BOOK: 'team/book' }).defaultBook, 'team/book');
  });

  it('prefers KOALA_SESSION_TOKEN', () => {
    const cfg = config({ envToken: 'from-env' });
    saveToken(cfg, 'from-file', 'me@example.com');
    assert.equal(loadToken(cfg), 'from-env');
  });
});

describe('Koala client', () => {
  it('sends the session token and returns the JSON body as sent', async () => {
    const cfg = config({ envToken: 'abc' });
    const { fetchApi, calls } = fakeFetch({ '/api/me/': () => json(200, { user: { email: 'a@b.c' }, teams: [] }) });
    const me = await new Koala(cfg, fetchApi).whoAmI();
    assert.equal(me.user.email, 'a@b.c');
    assert.equal(new Headers(calls[0].init.headers).get('X-Session-Token'), 'abc');
    assert.equal(new Headers(calls[0].init.headers).get('Authorization'), null);
  });

  it('turns a 401 into a re-login instruction', async () => {
    const { fetchApi } = fakeFetch({ '/api/me/': () => json(401, { detail: 'Invalid token.' }) });
    await assert.rejects(new Koala(config({ envToken: 'x' }), fetchApi).whoAmI(), /koala-mcp login/);
  });

  it('refuses to call without a token', () => {
    assert.throws(() => new Koala(config(), fetch).api(class {} as any), /Not signed in/);
  });

  it("relays Koala's refusal and names every refused row", async () => {
    const koala = new Koala(config({ envToken: 'x' }));
    const response = json(400, { error: 'This set of books is closed.', refused: [{ id: 4 }, { id: 6 }] });
    const failing = Promise.reject(Object.assign(new Error('Response returned an error code'), { response }));
    await assert.rejects(koala.call(failing), (error: KoalaError) => {
      assert.match(error.message, /^This set of books is closed\. \(2 rows refused: 4, 6; nothing was changed\)$/);
      assert.equal(error.status, 400);
      return true;
    });
  });

  it('resolves the book from the argument, then KOALA_BOOK, then the default', async () => {
    const { fetchApi } = fakeFetch({ '/api/me/': () => json(200, { default: { team: 't', book: 'b' }, teams: [] }) });
    assert.deepEqual(await new Koala(config({ envToken: 'x' }), fetchApi).book('x/y'), {
      teamSlug: 'x',
      bookSlug: 'y',
    });
    assert.deepEqual(await new Koala(config({ envToken: 'x', defaultBook: 'k/l' }), fetchApi).book(), {
      teamSlug: 'k',
      bookSlug: 'l',
    });
    assert.deepEqual(await new Koala(config({ envToken: 'x' }), fetchApi).book(), { teamSlug: 't', bookSlug: 'b' });
    assert.throws(() => parseBookRef('just-a-book'), /team_slug\/book_slug/);
  });
});

describe('compaction', () => {
  it('gives a feed row a numeric id, an unsigned amount and a direction, and drops unset flags', () => {
    const row = feedRow({
      id: '7',
      posted_date: '2026-11-03',
      account: { id: 1, name: 'Chequing', account_group: 1 },
      description: 'TRADER JOES',
      merchant_name: 'Trader Joes',
      payee: null,
      inflow: '0.00',
      outflow: '84.12',
      category: null,
      is_pending: false,
      is_void: false,
      is_reconciled: false,
      is_split: false,
      rule_match: { rule_name: 'Groceries', status: 'suggested', category_id: 16, category_name: 'Groceries' },
    });
    assert.deepEqual(row, {
      id: 7,
      date: '2026-11-03',
      account: { id: 1, name: 'Chequing' },
      description: 'TRADER JOES',
      merchant: 'Trader Joes',
      amount: '84.12',
      direction: 'out',
      rule_suggestion: { rule: 'Groceries', status: 'suggested', category_id: 16, category: 'Groceries' },
    });
    assert.equal(feedRow({ id: '2', inflow: '2500.00', outflow: '0.00' }).direction, 'in');
  });

  it('ranks categories by use and leaves archived ones out', () => {
    const body = pickers({
      accounts: [
        { id: 16, name: 'Groceries', account_type: 'expense', account_group_name: 'Regular' },
        { id: 99, name: 'Old', account_type: 'expense', is_archived: true },
      ],
      payees: [{ id: 1, name: 'Employer', created_at: 'x' }],
      account_groups: [{ id: 8, name: 'Regular', account_type: 'expense' }],
      category_usage: [{ account_id: 16, outflow: 12, inflow: 0 }],
    });
    assert.deepEqual(body.categories, [{ id: 16, name: 'Groceries', type: 'expense', group: 'Regular', used_out: 12 }]);
    assert.deepEqual(body.payees, [{ id: 1, name: 'Employer' }]);
  });

  it('counts a preview: totals of rows to import, duplicates and unreadable rows apart', () => {
    const summary = summarizePreview({
      transactions: [
        { row_number: 2, date: '2026-11-03', description: 'A', amount: '84.12', is_potential_duplicate: false },
        { row_number: 3, date: '2026-11-05', description: 'Pay', amount: '-2500.00', is_potential_duplicate: false },
        { row_number: 4, date: '2026-11-07', description: 'B', amount: '10.00', is_potential_duplicate: true },
        {
          row_number: 5,
          date: null,
          raw_date: '31/31',
          amount: '1.00',
          error: 'Invalid date: 31/31',
          error_field: 'date',
        },
      ],
    });
    assert.equal(summary.rows_in_file, 4);
    assert.equal(summary.will_import, 2);
    assert.equal(summary.money_out, '84.12');
    assert.equal(summary.money_in, '2500.00');
    assert.deepEqual([summary.first_date, summary.last_date], ['2026-11-03', '2026-11-07']);
    assert.equal(summary.potential_duplicates.count, 1);
    assert.deepEqual(summary.errors.rows, [{ row: 5, field: 'date', error: 'Invalid date: 31/31' }]);
  });

  it("shows a transfer pair with what Koala's Match would keep and void, or why it can't", () => {
    const leg = (id: string, account: string, outflow: string, inflow: string) => ({
      id,
      posted_date: '2026-11-03',
      account: { id: Number(id), name: account },
      description: 'TRANSFER',
      outflow,
      inflow,
    });
    const pair = {
      outflow: leg('7', 'Chequing', '500.00', '0.00'),
      inflow: leg('9', 'Savings', '0.00', '500.00'),
      amount: '500.00',
      date_gap_days: 1,
      proposal: { status: 'ready', code: 'source', message: 'kept: from the bank', keep_id: 7, archive_id: 9 },
    };
    const shown = transferPair(pair);
    assert.equal(shown.outflow.id, 7);
    assert.equal(shown.inflow.direction, 'in');
    assert.deepEqual(shown.match, { ready: true, keep_id: 7, archive_id: 9, why: 'kept: from the bank' });
    const blocked = transferPair({
      ...pair,
      proposal: { status: 'blocked', code: 'reconciled', message: 'Reconciled.', keep_id: null, archive_id: null },
    });
    assert.deepEqual(blocked.match, { ready: false, blocked: 'Reconciled.', code: 'reconciled' });
  });

  it('refuses an answer too large for the client', () => {
    const result = ok({ rows: 'x'.repeat(100_000) });
    assert.equal(result.isError, true);
    assert.deepEqual(ok({ created_at: 'drop me', amount: '1.00' }).content, [
      { type: 'text', text: '{"amount":"1.00"}' },
    ]);
  });
});

describe('login', () => {
  const prompts = (answers: string[]): Prompts => ({
    ask: async () => answers.shift()!,
    askHidden: async () => answers.shift()!,
    say: () => undefined,
  });

  it('completes an MFA sign-in and stores the final token, not the password', async () => {
    const cfg = config();
    const { fetchApi, calls } = fakeFetch({
      '/_allauth/app/v1/auth/login': () =>
        json(401, {
          data: { flows: [{ id: 'mfa_authenticate', is_pending: true }] },
          meta: { session_token: 'pending' },
        }),
      '/_allauth/app/v1/auth/2fa/authenticate': () =>
        json(200, { meta: { is_authenticated: true, session_token: 'final' } }),
    });
    await login(cfg, prompts(['me@example.com', 'secret', '123456']), fetchApi);
    assert.equal(loadToken(cfg), 'final');
    assert.equal(new Headers(calls[1].init.headers).get('X-Session-Token'), 'pending');
    assert.deepEqual(JSON.parse(String(calls[1].init.body)), { code: '123456' });
  });

  it("reports allauth's reason when sign-in fails", async () => {
    const { fetchApi } = fakeFetch({
      '/_allauth/app/v1/auth/login': () =>
        json(400, { errors: [{ message: 'The email address and/or password you specified are not correct.' }] }),
    });
    await assert.rejects(login(config(), prompts(['me@example.com', 'bad']), fetchApi), /not correct/);
  });
});

describe('MCP server', () => {
  async function connect(fetchApi: typeof fetch) {
    const server = buildServer(config({ envToken: 'x', defaultBook: 'team/book' }), fetchApi);
    const client = new Client({ name: 'test', version: '0' });
    const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
    await Promise.all([server.connect(serverSide), client.connect(clientSide)]);
    return client;
  }

  it('lists its tools, marking only writes as non-read-only', async () => {
    const client = await connect(fetch);
    const { tools } = await client.listTools();
    const writes = tools.filter((tool) => tool.annotations?.readOnlyHint === false).map((tool) => tool.name);
    assert.deepEqual(writes.sort(), [
      'categorize',
      'create_account',
      'create_account_group',
      'create_payee',
      'dismiss_transfer_matches',
      'edit_transactions',
      'import_bank_file',
      'match_transfers',
      'rename_payee',
      'update_account',
    ]);
    // Only Match voids anything (the duplicate leg), as the Inbox's Match does.
    const destructive = tools.filter((tool) => tool.annotations?.destructiveHint === true).map((tool) => tool.name);
    assert.deepEqual(destructive, ['match_transfers']);
  });

  it('categorizes through the feed API, as one request', async () => {
    const { fetchApi, calls } = fakeFetch({
      '/a/team/book/bankfeed/api/feed/categorize/': () => new Response(null, { status: 204 }),
    });
    const client = await connect(fetchApi);
    const result: any = await client.callTool({
      name: 'categorize',
      arguments: { transaction_ids: [1, 5], category_id: 16 },
    });
    assert.equal(result.isError, undefined);
    assert.deepEqual(JSON.parse(result.content[0].text), { categorized: 2, category_id: 16 });
    assert.equal(calls.length, 1);
    assert.deepEqual(JSON.parse(String(calls[0].init.body)), { rows: [{ id: 1 }, { id: 5 }], category_id: 16 });
  });

  it("returns Koala's refusal as a tool error", async () => {
    const { fetchApi } = fakeFetch({
      '/a/team/book/bankfeed/api/feed/categorize/': () => json(400, { error: 'This set of books is closed.' }),
    });
    const client = await connect(fetchApi);
    const result: any = await client.callTool({
      name: 'categorize',
      arguments: { transaction_ids: [1], category_id: 16 },
    });
    assert.equal(result.isError, true);
    assert.equal(result.content[0].text, 'This set of books is closed.');
  });

  it('matches transfer pairs one by one with the leg Koala proposed, and reports a refused pair', async () => {
    const { fetchApi, calls } = fakeFetch({
      '/a/team/book/bankfeed/api/feed/transfers/match/': (init) => {
        const body = JSON.parse(String(init.body));
        return body.transaction_a === 1
          ? json(200, { kept_id: 1, archived_id: 2, kept_journal_entry_id: 5, reason_code: 'source' })
          : json(409, { error: 'The suggestion changed.', proposal: { status: 'ready' } });
      },
    });
    const client = await connect(fetchApi);
    const result: any = await client.callTool({
      name: 'match_transfers',
      arguments: {
        pairs: [
          { outflow_id: 1, inflow_id: 2, archive_id: 2 },
          { outflow_id: 3, inflow_id: 4, archive_id: 4 },
        ],
      },
    });
    assert.equal(result.isError, undefined);
    assert.deepEqual(JSON.parse(result.content[0].text), {
      matched: 1,
      pairs: [{ kept_id: 1, voided_id: 2 }],
      failed: [{ outflow_id: 3, inflow_id: 4, error: 'The suggestion changed.' }],
    });
    assert.deepEqual(JSON.parse(String(calls[0].init.body)), {
      transaction_a: 1,
      transaction_b: 2,
      expected_archive_id: 2,
    });

    const refused: any = await client.callTool({
      name: 'match_transfers',
      arguments: { pairs: [{ outflow_id: 3, inflow_id: 4, archive_id: 4 }] },
    });
    assert.equal(refused.isError, true);
    assert.equal(refused.content[0].text, '3/4: The suggestion changed.');
  });

  it('reads a statement given as CSV text, uploading it as statement.csv', async () => {
    const { fetchApi, calls } = fakeFetch({
      '/a/team/book/bankfeed/api/feed/upload_parse/': () =>
        json(200, { headers: ['Date', 'Amount'], sample_rows: [['2026-11-03', '-84.12']], total_rows: 1 }),
    });
    const client = await connect(fetchApi);
    const csv = 'Date,Amount\n2026-11-03,-84.12\n';
    const result: any = await client.callTool({ name: 'inspect_bank_file', arguments: { content: csv } });
    assert.equal(result.isError, undefined);
    assert.deepEqual(JSON.parse(result.content[0].text).headers, [
      { index: 0, name: 'Date' },
      { index: 1, name: 'Amount' },
    ]);
    const file = (calls[0].init.body as FormData).get('file') as File;
    assert.equal(file.name, 'statement.csv');
    assert.equal(await file.text(), csv);
  });

  it('wants exactly one of path and content', async () => {
    const { fetchApi, calls } = fakeFetch({});
    const client = await connect(fetchApi);
    for (const args of [{}, { path: '/tmp/a.csv', content: 'Date,Amount' }]) {
      const result: any = await client.callTool({ name: 'inspect_bank_file', arguments: args });
      assert.equal(result.isError, true);
      assert.match(result.content[0].text, /exactly one of path/);
    }
    assert.equal(calls.length, 0);
  });

  it('serves each skill as a prompt whose text is the SKILL.md body', async () => {
    const client = await connect(fetch);
    const { prompts } = await client.listPrompts();
    assert.deepEqual(prompts.map((prompt) => prompt.name).sort(), [
      'koala-categorize',
      'koala-import',
      'koala-reports',
      'koala-transfers',
    ]);
    for (const { name } of prompts) {
      const markdown = packageFile(`skills/${name}/SKILL.md`);
      const { messages }: any = await client.getPrompt({ name });
      assert.equal(messages[0].content.text, markdown.replace(/^---\n[\s\S]*?\n---\n/, '').trim());
    }
    assert.equal(SKILL_PROMPTS[0].title, 'Import a bank statement into Koala Budget');
  });

  it('lists the same tools in the Claude Desktop manifest', async () => {
    const client = await connect(fetch);
    const { tools } = await client.listTools();
    const manifest = JSON.parse(packageFile('mcpb/manifest.json'));
    assert.deepEqual(manifest.tools.map((tool: any) => tool.name).sort(), tools.map((tool) => tool.name).sort());
    assert.equal(manifest.version, JSON.parse(packageFile('package.json')).version);
  });
});
