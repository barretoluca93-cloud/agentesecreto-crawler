import { z } from 'zod';

export const crawlInput = z.object({
  url: z.string().trim().max(4096).transform((v) => /^https?:\/\//i.test(v) ? v : `https://${v}`).pipe(z.url()).refine((v) => ['http:', 'https:'].includes(new URL(v).protocol), 'Use HTTP ou HTTPS.'),
  include_subdomains: z.boolean(),
  max_depth: z.number().int().min(1).max(10),
  max_pages: z.number().int().min(1).max(500),
});
export const jobInput = z.object({ id: z.string().regex(/^[A-Za-z0-9_-]{43}$/) });
export interface CrawlStatus {
  id: string; url: string; status: 'queued' | 'running' | 'completed' | 'failed';
  found: number; processed: number; errors: number; skipped: number; attempted: number;
  progress: number; current_url: string; warnings: string[];
  error_details: { url: string; message: string }[];
}
export interface CrawlDocument { url: string; title: string; markdown: string }
export interface Connection { state: 'ready' | 'unconfigured' | 'unavailable'; browser: boolean; message: string }
export type ApiResult<T> = { ok: true; value: T } | { ok: false; message: string };
