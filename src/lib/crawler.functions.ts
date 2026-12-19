import { createServerFn } from '@tanstack/react-start';
import { crawlInput, jobInput } from './crawler';
import type { ApiResult, Connection, CrawlDocument, CrawlStatus } from './crawler';
import { engineRequest } from './crawler.server';

export const getConnection = createServerFn({ method: 'GET' }).handler(async (): Promise<Connection> => {
  if (!process.env['CRAWLER_ENGINE_URL'] || !process.env['CRAWLER_API_KEY']) {
    return { state: 'unconfigured', browser: false, message: 'Conecte o motor Python no EasyPanel para iniciar uma extração real.' };
  }
  const result = await engineRequest<{ browser_enabled: boolean }>('/health');
  return result.ok ? { state: 'ready', browser: result.value.browser_enabled, message: 'Motor conectado. Pronto para extrair.' }
    : { state: 'unavailable', browser: false, message: result.message };
});
export const startCrawl = createServerFn({ method: 'POST' }).inputValidator((data) => crawlInput.parse(data)).handler(async ({ data }) => engineRequest<CrawlStatus>('/crawl', { body: data }));
export const getCrawlStatus = createServerFn({ method: 'GET' }).inputValidator((data) => jobInput.parse(data)).handler(async ({ data }) => engineRequest<CrawlStatus>(`/crawl/${data.id}`));
export const getCrawlMarkdown = createServerFn({ method: 'GET' }).inputValidator((data) => jobInput.parse(data)).handler(async ({ data }) => engineRequest<string>(`/crawl/${data.id}/markdown`, { text: true }));
export const getCrawlDocuments = createServerFn({ method: 'GET' }).inputValidator((data) => jobInput.parse(data)).handler(async ({ data }): Promise<ApiResult<CrawlDocument[]>> => {
  const documents: CrawlDocument[] = [];
  let offset: number | null = 0;
  while (offset !== null) {
    const result: ApiResult<{ documents: CrawlDocument[]; next_offset: number | null }> = await engineRequest(`/crawl/${data.id}/results?offset=${offset}&limit=50`);
    if (!result.ok) return result;
    documents.push(...result.value.documents);
    offset = result.value.next_offset;
    if (documents.length > 500) return { ok: false, message: 'O motor retornou mais páginas que o permitido.' };
  }
  return { ok: true, value: documents };
});
