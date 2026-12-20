import { describe, expect, it } from 'vitest';
import { crawlInput, jobInput } from '@/lib/crawler';
const input = { url: 'https://example.org', include_subdomains: false, max_depth: 3, max_pages: 50 };
describe('Crawl limits from the brief', () => {
  it('accepts depths 1 through 10, and rejects values outside the range', () => {
    expect(crawlInput.safeParse({ ...input, max_depth: 1 }).success).toBe(true);
    expect(crawlInput.safeParse({ ...input, max_depth: 10 }).success).toBe(true);
    expect(crawlInput.safeParse({ ...input, max_depth: 0 }).success).toBe(false);
    expect(crawlInput.safeParse({ ...input, max_depth: 11 }).success).toBe(false);
  });
  it('requires a positive page limit', () => {
    expect(crawlInput.safeParse({ ...input, max_pages: 0 }).success).toBe(false);
    expect(crawlInput.safeParse({ ...input, max_pages: 1 }).success).toBe(true);
  });
  it('accepts a bare domain and normalizes it to HTTPS', () => {
    expect(crawlInput.parse({ ...input, url: 'example.org' }).url).toBe('https://example.org');
  });
  it('does not accept path injection as an execution id', () => {
    expect(jobInput.safeParse({ id: '../health' }).success).toBe(false);
  });
});

describe('Engine address', () => {
  it('accepts HTTPS and HTTP only for internal service names', async () => {
    const { engineUrlAllowed } = await import('@/lib/crawler.server');
    expect(engineUrlAllowed(new URL('https://crawler.exemplo.com.br'))).toBe(true);
    expect(engineUrlAllowed(new URL('http://n8n_crawler:8000'))).toBe(true);
    expect(engineUrlAllowed(new URL('http://crawler.exemplo.com.br'))).toBe(false);
    expect(engineUrlAllowed(new URL('http://localhost:8000'))).toBe(false);
    expect(engineUrlAllowed(new URL('https://user:pw@crawler.exemplo.com.br'))).toBe(false);
  });
});
