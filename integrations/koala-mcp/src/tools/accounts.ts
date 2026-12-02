import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { AccountsApi, type ManagedPayee } from 'api-client';
import { z } from 'zod';

import { board } from '../compact.js';
import { KoalaError, type Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ, WRITE, bookArg, idArg } from './common.js';

const accountType = z.enum(['asset', 'liability', 'income', 'expense', 'goal']);

export function registerAccountTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'get_chart_of_accounts',
    {
      title: 'Chart of accounts',
      description:
        'Every account by type (asset, liability, income, expense, goal), then group, in board order, with ' +
        'balances. Group ids are what create_account takes.',
      inputSchema: { book: bookArg },
      annotations: READ,
    },
    handle(async ({ book }) => {
      const params = await koala.book(book);
      return board(await koala.call(koala.api(AccountsApi).accountsBoardRetrieveRaw(params)));
    }),
  );

  server.registerTool(
    'create_account',
    {
      title: 'Create an account or category',
      description:
        "Add an account at the bottom of a group. Its type is the group's: an expense or income group makes a " +
        'category; an asset or liability group makes a bank or card account, which gets a bank feed.',
      inputSchema: { book: bookArg, name: z.string().min(1), group_id: idArg },
      annotations: WRITE,
    },
    handle(async ({ book, name, group_id }) => {
      const params = await koala.book(book);
      return koala.call(
        koala
          .api(AccountsApi)
          .accountsBoardCreateAccountRaw({ ...params, boardCreateAccount: { name, groupId: group_id } }),
      );
    }),
  );

  server.registerTool(
    'create_account_group',
    {
      title: 'Create an account group',
      description: 'Add a group at the bottom of its type\'s section (e.g. an expense group "Kids").',
      inputSchema: { book: bookArg, name: z.string().min(1), account_type: accountType },
      annotations: WRITE,
    },
    handle(async ({ book, name, account_type }) => {
      const params = await koala.book(book);
      return koala.call(
        koala
          .api(AccountsApi)
          .accountsBoardCreateGroupRaw({ ...params, boardCreateGroup: { name, accountType: account_type } }),
      );
    }),
  );

  server.registerTool(
    'update_account',
    {
      title: 'Update an account',
      description:
        'Rename an account, move it to another group of the same type, set its institution, or hide/show it.',
      inputSchema: {
        book: bookArg,
        account_id: idArg,
        name: z.string().min(1).optional(),
        group_id: idArg.optional(),
        institution_id: idArg.nullable().optional().describe('null clears it'),
        hidden: z.boolean().optional(),
      },
      annotations: WRITE,
    },
    handle(async ({ book, account_id, name, group_id, institution_id, hidden }) => {
      if ([name, group_id, institution_id, hidden].every((value) => value === undefined)) {
        throw new KoalaError('Nothing to change: give name, group_id, institution_id or hidden.');
      }
      const params = await koala.book(book);
      const account = await koala.call(
        koala.api(AccountsApi).accountsAccountsPartialUpdateRaw({
          ...params,
          id: account_id,
          patchedManagedAccount: { name, accountGroup: group_id, institution: institution_id, isHidden: hidden },
        }),
      );
      return {
        id: account.id,
        name: account.name,
        group: account.account_group_name,
        type: account.account_type,
        institution: account.institution_name || null,
        hidden: account.is_hidden,
      };
    }),
  );

  server.registerTool(
    'list_payees',
    {
      title: 'List payees',
      description: "The book's payees with how many transactions use each, optionally filtered by a name fragment.",
      inputSchema: { book: bookArg, search: z.string().optional().describe('Case-insensitive name fragment') },
      annotations: READ,
    },
    handle(async ({ book, search }) => {
      const params = await koala.book(book);
      const payees = await koala.call<any[]>(koala.api(AccountsApi).accountsPayeesListRaw(params));
      const needle = search?.trim().toLowerCase();
      return payees
        .filter((payee) => !needle || payee.name.toLowerCase().includes(needle))
        .map((payee) => ({
          id: payee.id,
          name: payee.name,
          transactions: payee.transaction_count,
          last_used: payee.last_used,
        }));
    }),
  );

  server.registerTool(
    'create_payee',
    {
      title: 'Create a payee',
      inputSchema: { book: bookArg, name: z.string().min(1) },
      annotations: WRITE,
    },
    handle(async ({ book, name }) => {
      const params = await koala.book(book);
      const payee = await koala.call(
        koala.api(AccountsApi).accountsPayeesCreateRaw({ ...params, managedPayee: { name } as ManagedPayee }),
      );
      return { id: payee.id, name: payee.name };
    }),
  );

  server.registerTool(
    'rename_payee',
    {
      title: 'Rename a payee',
      description: 'Rename a payee; every transaction that uses it shows the new name.',
      inputSchema: { book: bookArg, payee_id: idArg, name: z.string().min(1) },
      annotations: WRITE,
    },
    handle(async ({ book, payee_id, name }) => {
      const params = await koala.book(book);
      const payee = await koala.call(
        koala
          .api(AccountsApi)
          .accountsPayeesPartialUpdateRaw({ ...params, id: payee_id, patchedManagedPayee: { name } }),
      );
      return { id: payee.id, name: payee.name };
    }),
  );
}
