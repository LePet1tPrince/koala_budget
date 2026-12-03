import type { CallToolResult } from '@modelcontextprotocol/sdk/types.js';

import { KoalaError } from './koala.js';

/**
 * Past this, a client truncates or refuses the result (Claude Code's default MCP
 * output limit is 25k tokens), so a tool asks for a narrower question instead.
 */
export const MAX_RESULT_CHARS = 80_000;

/** Bookkeeping timestamps say nothing about the money; dropping them keeps answers small. */
const NOISE_KEYS = new Set(['created_at', 'updated_at']);

export function prune(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(prune);
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value)
        .filter(([key]) => !NOISE_KEYS.has(key))
        .map(([key, inner]) => [key, prune(inner)]),
    );
  }
  return value;
}

export function ok(data: unknown): CallToolResult {
  const text = typeof data === 'string' ? data : JSON.stringify(prune(data));
  if (text.length > MAX_RESULT_CHARS) {
    return fail(
      `The answer is ${text.length.toLocaleString('en-US')} characters, too large to return. Ask a narrower ` +
        'question: a shorter date range, fewer report columns, one account, or a later page.',
    );
  }
  return { content: [{ type: 'text', text }] };
}

export function fail(message: string): CallToolResult {
  return { isError: true, content: [{ type: 'text', text: message }] };
}

/** A tool body: its return value is the result; a `KoalaError` is the server's own message, returned as a tool error. */
export function handle<A>(body: (args: A) => Promise<unknown>): (args: A) => Promise<CallToolResult> {
  return async (args: A) => {
    try {
      return ok(await body(args));
    } catch (error: any) {
      if (error instanceof KoalaError) return fail(error.message);
      return fail(`Unexpected error: ${error?.message ?? String(error)}`);
    }
  };
}
