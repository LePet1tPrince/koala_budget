import { readFile, stat } from 'node:fs/promises';
import { homedir } from 'node:os';
import { basename, resolve } from 'node:path';

import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { BankFeedApi } from 'api-client';
import { z } from 'zod';

import { feedAccount } from '../compact.js';
import { KoalaError, type BookParams, type Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ, WRITE, bookArg, idArg, toDate } from './common.js';

/** The web app caps its other uploads at 20 MB (`docs/api-guide.md`); bank files get the same cap here. */
const MAX_FILE_BYTES = 20 * 1024 * 1024;
/** Rows per `upload_confirm` request. */
const CONFIRM_BATCH = 500;
/** Rows listed by name in a preview; the counts always cover all of them. */
const LISTED_ROWS = 50;

const column = z.number().int().min(0);

export const columnMapping = z
  .object({
    date: column.describe('Column index (0-based) of the transaction date'),
    amount: column
      .optional()
      .describe(
        'One signed amount column. Koala reads a POSITIVE amount as money OUT. Most banks write purchases as ' +
          'negative: then set invert_amounts. Use either amount, or inflow/outflow.',
      ),
    inflow: column.optional().describe('Column of money in (deposits), when the file splits amounts in two'),
    outflow: column.optional().describe('Column of money out (payments), when the file splits amounts in two'),
    description: column.optional().describe('Column of the bank description'),
    payee: column.optional().describe('Column of the payee or merchant'),
    invert_amounts: z.boolean().optional().describe('Flip the sign of a single amount column'),
    has_headers: z.boolean().optional().describe('Whether row 1 is headers (default true)'),
  })
  .refine((m) => m.amount !== undefined || m.inflow !== undefined || m.outflow !== undefined, {
    message: 'Map `amount`, or `inflow` and/or `outflow`.',
  });

type ColumnMapping = z.infer<typeof columnMapping>;

const fileArgs = {
  book: bookArg,
  path: z
    .string()
    .min(1)
    .optional()
    .describe('Path of the bank statement on this computer (.csv, .xlsx or .xls). Give path or content.'),
  content: z
    .string()
    .min(1)
    .optional()
    .describe(
      "The CSV file's full text, for a statement attached to the chat rather than saved on disk. Give path or " +
        'content; an Excel file needs path.',
    ),
};

const mappingArgs = {
  ...fileArgs,
  account_id: idArg.describe('The bank or card account the rows belong to (list_feed_accounts)'),
  column_mapping: columnMapping,
  date_format: z
    .string()
    .optional()
    .describe('strptime format of the date column, e.g. "%m/%d/%Y". Leave out to let Koala detect it.'),
};

/** The name an attached CSV is uploaded under: Koala's parser picks the format from the extension. */
export const CONTENT_FILENAME = 'statement.csv';

/** The statement as the upload endpoints take it: read from `path`, or built from `content` (CSV text). */
export async function readBankFile({ path, content }: { path?: string; content?: string }): Promise<File> {
  if ((path === undefined) === (content === undefined)) {
    throw new KoalaError('Give exactly one of path (a file on this computer) or content (the CSV text).');
  }
  if (content !== undefined) {
    const bytes = new TextEncoder().encode(content);
    if (bytes.length > MAX_FILE_BYTES) throw new KoalaError('The CSV text is over 20 MB; split it by date range.');
    return new File([bytes], CONTENT_FILENAME, { type: 'text/csv' });
  }
  const full = resolve(path.startsWith('~/') ? homedir() + path.slice(1) : path);
  const info = await stat(full).catch((): null => null);
  if (!info?.isFile()) throw new KoalaError(`No file at ${full}.`);
  if (info.size > MAX_FILE_BYTES) throw new KoalaError(`${full} is over 20 MB; split it by date range.`);
  return new File([await readFile(full)], basename(full));
}

const cents = (amount: string) => Math.round(Number(amount) * 100);
const money = (value: number) => (value / 100).toFixed(2);

/** A previewed row as Claude needs it: unsigned amount, with a direction ("out" = money leaving the account). */
function previewRow(row: any) {
  const value = cents(row.amount ?? '0');
  return {
    row: row.row_number,
    date: row.date,
    payee: row.payee || undefined,
    description: row.description || undefined,
    amount: money(Math.abs(value)),
    direction: value > 0 ? 'out' : 'in',
  };
}

/** What `upload_preview` found, counted over every row; individual rows listed up to `LISTED_ROWS`. */
export function summarizePreview(body: any) {
  const rows: any[] = body.transactions || [];
  const errors = rows.filter((row) => row.error);
  const ready = rows.filter((row) => !row.error);
  const duplicates = ready.filter((row) => row.is_potential_duplicate);
  const fresh = ready.filter((row) => !row.is_potential_duplicate);
  const amounts = fresh.map((row) => cents(row.amount ?? '0'));
  const dates = ready
    .map((row) => row.date)
    .filter(Boolean)
    .sort();
  return {
    rows_in_file: rows.length,
    will_import: fresh.length,
    first_date: dates[0] ?? null,
    last_date: dates[dates.length - 1] ?? null,
    money_out: money(amounts.filter((v) => v > 0).reduce((a, b) => a + b, 0)),
    money_in: money(-amounts.filter((v) => v < 0).reduce((a, b) => a + b, 0)),
    sample: fresh.slice(0, 5).map(previewRow),
    potential_duplicates: {
      count: duplicates.length,
      note: 'Already in this account (same date and amount, and description). Skipped unless listed in import_duplicate_rows.',
      rows: duplicates.slice(0, LISTED_ROWS).map(previewRow),
    },
    errors: {
      count: errors.length,
      note: 'Rows Koala cannot read; they are never imported.',
      rows: errors.slice(0, LISTED_ROWS).map((row) => ({
        row: row.row_number,
        field: row.error_field,
        error: row.error,
      })),
    },
  };
}

async function preview(
  koala: Koala,
  book: BookParams,
  args: { path?: string; content?: string; account_id: number; column_mapping: ColumnMapping; date_format?: string },
) {
  return koala.call(
    koala.api(BankFeedApi).bankFeedUploadPreviewRaw({
      ...book,
      file: await readBankFile(args),
      accountId: args.account_id,
      columnMapping: JSON.stringify(args.column_mapping),
      categoryMappings: '[]',
      dateFormat: args.date_format || undefined,
    }),
  );
}

export function registerFeedTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'list_feed_accounts',
    {
      title: 'List bank and card accounts',
      description:
        'The accounts that hold a bank feed (checking, savings, cards, loans): id, balance, how many rows are ' +
        'uncategorized, latest transaction date.',
      inputSchema: { book: bookArg },
      annotations: READ,
    },
    handle(async ({ book }) => {
      const params = await koala.book(book);
      const accounts = await koala.call<any[]>(koala.api(BankFeedApi).bankFeedFeedAccountsRaw(params));
      return accounts.map(feedAccount);
    }),
  );

  server.registerTool(
    'inspect_bank_file',
    {
      title: 'Read a bank statement file',
      description:
        "Step 1 of an import. Reads a bank statement through Koala's parser and returns its headers and first " +
        'rows, to choose a column_mapping. Imports nothing. Give the file as path (a CSV or Excel file on this ' +
        'computer) or content (the text of a CSV attached to the chat); pass the same one to steps 2 and 3.',
      inputSchema: fileArgs,
      annotations: READ,
    },
    handle(async ({ book, path, content }) => {
      const params = await koala.book(book);
      const body = await koala.call(
        koala.api(BankFeedApi).bankFeedUploadParseRaw({ ...params, file: await readBankFile({ path, content }) }),
      );
      if (body.error) throw new KoalaError(body.error);
      return {
        total_rows: body.total_rows,
        headers: (body.headers || []).map((name: string, index: number) => ({ index, name })),
        sample_rows: body.sample_rows,
      };
    }),
  );

  server.registerTool(
    'preview_bank_import',
    {
      title: 'Preview a bank import',
      description:
        'Step 2. Applies a column mapping to the file and reports what an import would do: rows to import, totals ' +
        'in and out, date range, rows Koala cannot read, and rows already in the account. Imports nothing. Check ' +
        'money_out/money_in against the statement: if they are swapped, flip invert_amounts.',
      inputSchema: mappingArgs,
      annotations: READ,
    },
    handle(async (args) => summarizePreview(await preview(koala, await koala.book(args.book), args))),
  );

  server.registerTool(
    'import_bank_file',
    {
      title: 'Import a bank statement',
      description:
        "Step 3, after the user has seen the preview. Adds the readable rows to the account's bank feed (the Inbox) " +
        'as the web upload wizard does: potential duplicates are skipped unless their row numbers are in ' +
        'import_duplicate_rows. Matching rules suggest or post categories as rows arrive.',
      inputSchema: {
        ...mappingArgs,
        import_duplicate_rows: z
          .array(z.number().int())
          .optional()
          .describe('Row numbers flagged as potential duplicates that the user wants imported anyway'),
      },
      annotations: WRITE,
    },
    handle(async (args) => {
      const book = await koala.book(args.book);
      const body = await preview(koala, book, args);
      const keep = new Set(args.import_duplicate_rows ?? []);
      const rows = (body.transactions || []).filter((row: any) => !row.error && row.date && row.amount != null);
      const unreadable = (body.transactions || []).length - rows.length;
      const transactions = rows.map((row: any) => ({
        date: toDate(row.date)!,
        description: row.description,
        payee: row.payee,
        amount: row.amount,
        skip: row.is_potential_duplicate && !keep.has(row.row_number),
      }));

      const totals = { created: 0, skipped: 0, errors: 0, rules_suggested: 0, rules_auto_posted: 0 };
      const api = koala.api(BankFeedApi);
      for (let start = 0; start < transactions.length; start += CONFIRM_BATCH) {
        const batch = transactions.slice(start, start + CONFIRM_BATCH);
        let result: any;
        try {
          result = await koala.call(
            api.bankFeedUploadConfirmRaw({
              ...book,
              // Duplicates were decided per row above, as the web wizard does.
              uploadConfirmRequest: { accountId: args.account_id, transactions: batch, skipDuplicates: false },
            }),
          );
        } catch (error: any) {
          throw new KoalaError(
            `${error.message} (stopped after ${totals.created} rows were created; ` +
              `${transactions.length - start} rows from file row ${rows[start].row_number} on were not sent)`,
          );
        }
        totals.created += result.created_count || 0;
        totals.skipped += result.skipped_count || 0;
        totals.errors += result.error_count || 0;
        totals.rules_suggested += result.rules_suggested || 0;
        totals.rules_auto_posted += result.rules_auto_posted || 0;
      }
      return { ...totals, unreadable_rows_not_sent: unreadable };
    }),
  );
}
