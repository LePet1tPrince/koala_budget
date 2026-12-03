import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';

import categorizeSkill from '../skills/koala-categorize/SKILL.md';
import importSkill from '../skills/koala-import/SKILL.md';
import reportsSkill from '../skills/koala-reports/SKILL.md';
import transfersSkill from '../skills/koala-transfers/SKILL.md';

/** A skill as an MCP prompt: Claude Code loads the SKILL.md files as skills, Claude Desktop lists these. */
export interface SkillPrompt {
  name: string;
  title: string;
  description: string;
  body: string;
}

/** Splits a SKILL.md into its frontmatter's `name` and `description` and the body; the title is the body's H1. */
export function parseSkill(markdown: string): SkillPrompt {
  const match = markdown.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/);
  if (!match) throw new Error('SKILL.md has no frontmatter');
  const field = (key: string) => match[1].match(new RegExp(`^${key}:\\s*(.+)$`, 'm'))?.[1].trim();
  const body = match[2].trim();
  const name = field('name');
  const description = field('description');
  if (!name || !description) throw new Error('SKILL.md frontmatter needs name and description');
  return { name, description, body, title: body.match(/^# (.+)$/m)?.[1].trim() ?? name };
}

export const SKILL_PROMPTS: SkillPrompt[] = [importSkill, transfersSkill, categorizeSkill, reportsSkill].map(
  parseSkill,
);

export function registerPrompts(server: McpServer): void {
  for (const { name, title, description, body } of SKILL_PROMPTS) {
    server.registerPrompt(name, { title, description }, () => ({
      messages: [{ role: 'user', content: { type: 'text', text: body } }],
    }));
  }
}
