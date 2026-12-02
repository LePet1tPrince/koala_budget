import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { BankFeedApi } from 'api-client';
import { z } from 'zod';

import { feedRow, page, pickers } from '../compact.js';
import { KoalaError, type Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ, WRITE, bookArg, dateArg, idArg, toDate } from './common.js';

/** `similar_categories` takes at most this many ids (`MAX_SIMILAR_CATEGORY_IDS`). */
const MAX_SUGGEST_IDS = 50;
/** Batch feed endpoints take at most this many ids. */
const MAX_BATCH_IDS = 1000;

const transactionIds = z.array(idArg).min(1).max(MAX_BATCH_IDS).describe('Feed row ids (from list_feed_transactions)');

export function registerCategorizeTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'list_feed_transactions',
    {
      title: 'List bank feed transactions',
      description:
        'Rows of the bank feed (the Inbox), newest first, one page at a time. By default only rows with no ' +
        'category yet. `amount` is unsigned: direction "out" is money leaving the account, "in" money arriving. ' +
        '`rule_suggestion` is a category a rule proposed but did not post.',
      inputSchema: {
        book: bookArg,
        only_uncategorized: z.boolean().default(true),
        account_ids: z.array(idArg).optional().describe('Only these feed accounts'),
        start_date: dateArg.optional(),
        end_date: dateArg.optional(),
        page: z.number().int().min(1).default(1),
        page_size: z.union([z.literal(25), z.literal(50), z.literal(100), z.literal(200)]).default(100),
      },
      annotations: READ,
    },
    handle(async (args) => {
      const params = await koala.book(args.book);
      const body = await koala.call(
        koala.api(BankFeedApi).bankFeedFeedListRaw({
          ...params,
          uncategorized: args.only_uncategorized || undefined,
          account: args.account_ids?.join(','),
          startDate: toDate(args.start_date),
          endDate: toDate(args.end_date),
          view: 'active',
          sort: 'date',
          dir: 'desc',
          page: args.page,
          pageSize: args.page_size,
        }),
      );
      return page(body, args.page, feedRow);
    }),
  );

  server.registerTool(
    'get_category_options',
    {
      title: 'Category options',
      description:
        'Everything a feed row can be categorized to (expense and income categories, goals with what they still ' +
        'need, and asset/liability accounts for transfers), with how often each was chosen for money out ' +
        '(used_out) and in (used_in); the payees; and the groups a new category can be created in.',
      inputSchema: { book: bookArg },
      annotations: READ,
    },
    handle(async ({ book }) => {
      const params = await koala.book(book);
      return pickers(await koala.call(koala.api(BankFeedApi).bankFeedPickersRaw(params)));
    }),
  );

  server.registerTool(
    'suggest_categories',
    {
      title: 'Suggest categories from history',
      description:
        "Koala's own suggestions for feed rows, from how similar rows were categorized before (same payee, same " +
        `description, or similar wording), strongest first, with the count behind each. At most ${MAX_SUGGEST_IDS} ids per call.`,
      inputSchema: { book: bookArg, transaction_ids: z.array(idArg).min(1).max(MAX_SUGGEST_IDS) },
      annotations: READ,
    },
    handle(async ({ book, transaction_ids }) => {
      const params = await koala.book(book);
      const rows = await koala.call<any[]>(
        koala.api(BankFeedApi).bankFeedSimilarCategoriesRaw({ ...params, ids: transaction_ids.join(',') }),
      );
      const byTransaction: Record<string, any[]> = {};
      for (const row of rows) {
        (byTransaction[row.transaction_id] ??= []).push({
          category_id: row.category_id,
          category: row.category_name,
          match: row.match_type,
          times: row.count,
        });
      }
      const missing = transaction_ids.filter((id) => !byTransaction[id]);
      return { suggestions: byTransaction, no_suggestion: missing };
    }),
  );

  server.registerTool(
    'categorize',
    {
      title: 'Categorize feed rows',
      description:
        'Put feed rows in one category (an already-categorized row moves to it). All or nothing: a row in a ' +
        'closed period or reconciled refuses the whole call and names it. Koala learns from it for rules.',
      inputSchema: { book: bookArg, transaction_ids: transactionIds, category_id: idArg },
      annotations: WRITE,
    },
    handle(async ({ book, transaction_ids, category_id }) => {
      const params = await koala.book(book);
      await koala.call(
        koala.api(BankFeedApi).bankFeedTransactionsCategorizeRaw({
          ...params,
          categorizeTransactionsRequest: { rows: transaction_ids.map((id) => ({ id })), categoryId: category_id },
        }),
      );
      return { categorized: transaction_ids.length, category_id };
    }),
  );

  server.registerTool(
    'edit_transactions',
    {
      title: 'Edit feed rows',
      description:
        'Change the payee, description, date or category of one or more feed rows (the fields given; the rest ' +
        'stay). An empty payee or description clears it. Same refusals as categorize.',
      inputSchema: {
        book: bookArg,
        transaction_ids: transactionIds,
        payee: z.string().optional().describe('New payee name; created if new'),
        description: z.string().optional(),
        date: dateArg.optional(),
        category_id: idArg.optional(),
      },
      annotations: WRITE,
    },
    handle(async ({ book, transaction_ids, payee, description, date, category_id }) => {
      if ([payee, description, date, category_id].every((value) => value === undefined)) {
        throw new KoalaError('Nothing to change: give payee, description, date or category_id.');
      }
      const params = await koala.book(book);
      await koala.call(
        koala.api(BankFeedApi).bankFeedBatchEditRaw({
          ...params,
          patchedBatchEditRequest: {
            ids: transaction_ids,
            payee,
            description,
            date: toDate(date),
            categoryId: category_id,
          },
        }),
      );
      return { edited: transaction_ids.length };
    }),
  );
}
