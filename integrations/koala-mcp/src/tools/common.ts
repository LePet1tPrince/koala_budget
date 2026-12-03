import type { ToolAnnotations } from '@modelcontextprotocol/sdk/types.js';
import { z } from 'zod';

import { apiDate } from '../../../../assets/javascript/api.js';

export const bookArg = z
  .string()
  .optional()
  .describe('The book, as "team_slug/book_slug" (from list_books). Default: KOALA_BOOK, else your default book.');

export const dateArg = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Use YYYY-MM-DD');
export const monthArg = z.string().regex(/^\d{4}-\d{2}$/, 'Use YYYY-MM');
export const idArg = z.number().int().positive();

/** A `YYYY-MM-DD` day as the generated client's `Date` (UTC midnight, so it serializes back to the same day). */
export const toDate = (value?: string | null): Date | undefined => apiDate(value);

export const READ: ToolAnnotations = { readOnlyHint: true, openWorldHint: false };
/** Writes that add or change rows; they never delete or void anything. */
export const WRITE: ToolAnnotations = { readOnlyHint: false, destructiveHint: false, openWorldHint: false };
/** A write that voids rows, as the web app's own action does (the Inbox's Voided view can restore them). */
export const VOIDS: ToolAnnotations = { readOnlyHint: false, destructiveHint: true, openWorldHint: false };
