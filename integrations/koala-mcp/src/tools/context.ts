import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';

import type { Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ } from './common.js';

export function registerContextTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'list_books',
    {
      title: 'List books',
      description:
        'Who is signed in, and every set of books they can open (`ref` is the "team_slug/book_slug" other tools ' +
        'take as `book`). `default` is the book tools use when `book` is left out.',
      annotations: READ,
    },
    handle(async () => {
      const me = await koala.whoAmI(true);
      const books = (me.teams || []).flatMap((team: any) =>
        (team.books || []).map((book: any) => ({
          ref: `${team.slug}/${book.slug}`,
          name: book.name,
          team: team.name,
          role: team.role,
          ...(book.is_archived ? { archived: true } : {}),
        })),
      );
      let defaultRef: string | null = null;
      try {
        const book = await koala.book();
        defaultRef = `${book.teamSlug}/${book.bookSlug}`;
      } catch {
        // No default: tools will ask for `book`.
      }
      return { user: me.user?.email, site: koala.config.baseUrl, default: defaultRef, books };
    }),
  );
}
