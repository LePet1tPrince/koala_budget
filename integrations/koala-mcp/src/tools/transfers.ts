import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { BankFeedApi } from 'api-client';
import { z } from 'zod';

import { transferPair } from '../compact.js';
import { KoalaError, type Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ, VOIDS, WRITE, bookArg, idArg } from './common.js';

/** Pairs per match or dismiss call. Each pair is its own request, as in the Inbox. */
const MAX_PAIRS = 100;

const legIds = {
  outflow_id: idArg.describe("The pair's outflow leg (outflow.id from list_transfer_matches)"),
  inflow_id: idArg.describe("The pair's inflow leg (inflow.id)"),
};

type Failure = { outflow_id: number; inflow_id: number; error: string };

/**
 * Runs `request` for each pair, one at a time, collecting what succeeded and what Koala refused.
 * A refusal changes nothing for that pair (each is its own transaction), so the rest still run.
 * When every pair is refused, the call is an error.
 */
async function eachPair<P extends { outflow_id: number; inflow_id: number }, R>(
  pairs: P[],
  request: (pair: P) => Promise<R>,
): Promise<{ done: R[]; failed: Failure[] }> {
  const done: R[] = [];
  const failed: Failure[] = [];
  for (const pair of pairs) {
    try {
      done.push(await request(pair));
    } catch (error: any) {
      if (!(error instanceof KoalaError)) throw error;
      failed.push({ outflow_id: pair.outflow_id, inflow_id: pair.inflow_id, error: error.message });
    }
  }
  if (done.length === 0 && failed.length > 0) {
    throw new KoalaError(failed.map((f) => `${f.outflow_id}/${f.inflow_id}: ${f.error}`).join('\n'));
  }
  return { done, failed };
}

export function registerTransferTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'list_transfer_matches',
    {
      title: 'Find duplicate transfers',
      description:
        "Pairs of feed rows that look like one transfer between two of the user's own accounts, reported by both " +
        'banks: equal amounts, opposite directions, posted a few days apart at most. Categorizing both legs would ' +
        'count the movement twice. Each pair has `match`: when ready, Match keeps keep_id (categorized as the ' +
        'transfer to the other account) and voids archive_id, and `why` says why that leg is kept; otherwise ' +
        '`blocked` says why Match is unavailable (e.g. a reconciled or split leg). Reads only.',
      inputSchema: {
        book: bookArg,
        account_id: idArg.optional().describe('Only pairs with a leg in this feed account'),
      },
      annotations: READ,
    },
    handle(async ({ book, account_id }) => {
      const params = await koala.book(book);
      const pairs = await koala.call<any[]>(
        koala.api(BankFeedApi).bankFeedTransferSuggestionsRaw({ ...params, account: account_id }),
      );
      return { count: pairs.length, pairs: pairs.map(transferPair) };
    }),
  );

  server.registerTool(
    'match_transfers',
    {
      title: 'Match duplicate transfers',
      description:
        "Matches pairs from list_transfer_matches, as the Inbox's Match does, after the user agrees: for each pair " +
        'Koala voids the archive_id leg and categorizes the kept leg as the transfer, so one entry books both ' +
        'accounts. Pass the archive_id the user was shown; if Koala would now archive the other leg it refuses ' +
        'that pair, so list again. Pairs are matched one by one; a refused pair changes nothing. The voided leg ' +
        "can be restored from the Inbox's Voided view.",
      inputSchema: {
        book: bookArg,
        pairs: z
          .array(z.object({ ...legIds, archive_id: idArg.describe('match.archive_id: the leg that will be voided') }))
          .min(1)
          .max(MAX_PAIRS),
      },
      annotations: VOIDS,
    },
    handle(async ({ book, pairs }) => {
      const params = await koala.book(book);
      const api = koala.api(BankFeedApi);
      const { done, failed } = await eachPair(pairs, async (pair) => {
        const body = await koala.call(
          api.bankFeedTransferMatchRaw({
            ...params,
            transferMatchRequest: {
              transactionA: pair.outflow_id,
              transactionB: pair.inflow_id,
              expectedArchiveId: pair.archive_id,
            },
          }),
        );
        return { kept_id: body.kept_id, voided_id: body.archived_id };
      });
      return { matched: done.length, pairs: done, failed };
    }),
  );

  server.registerTool(
    'dismiss_transfer_matches',
    {
      title: 'Dismiss transfer suggestions',
      description:
        'Marks pairs from list_transfer_matches as not one transfer (e.g. two genuine payments of the same ' +
        'amount), so Koala stops suggesting them. Changes no transaction.',
      inputSchema: { book: bookArg, pairs: z.array(z.object(legIds)).min(1).max(MAX_PAIRS) },
      annotations: WRITE,
    },
    handle(async ({ book, pairs }) => {
      const params = await koala.book(book);
      const api = koala.api(BankFeedApi);
      const { done, failed } = await eachPair(pairs, async (pair) => {
        await koala.call(
          api.bankFeedTransferDismissRaw({
            ...params,
            transferDismissRequest: { transactionA: pair.outflow_id, transactionB: pair.inflow_id },
          }),
        );
        return { outflow_id: pair.outflow_id, inflow_id: pair.inflow_id };
      });
      return { dismissed: done.length, failed };
    }),
  );
}
