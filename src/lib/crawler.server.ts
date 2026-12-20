import type { ApiResult } from './crawler';

/** HTTPS everywhere; plain HTTP only for an internal Docker service name such as `n8n_crawler`, which never leaves the server. */
export function engineUrlAllowed(url: URL): boolean {
  if (url.username || url.password || url.search || url.hash) return false;
  if (url.protocol === 'https:') return true;
  return url.protocol === 'http:' && /^[a-z0-9_-]+$/i.test(url.hostname) && url.hostname !== 'localhost';
}

export async function engineRequest<T>(path: string, options?: { body?: unknown; text?: boolean }): Promise<ApiResult<T>> {
  const base = process.env['CRAWLER_ENGINE_URL'];
  const key = process.env['CRAWLER_API_KEY'];
  if (!base || !key) return { ok: false, message: 'Motor não conectado. Configure CRAWLER_ENGINE_URL e CRAWLER_API_KEY no servidor da interface.' };
  try {
    const url = new URL(base);
    if (!engineUrlAllowed(url)) {
      return { ok: false, message: 'O endereço do motor deve usar HTTPS (ou HTTP só na rede interna do EasyPanel), sem credenciais ou parâmetros.' };
    }
    const response = await fetch(`${base.replace(/\/$/, '')}${path}`, {
      method: options?.body ? 'POST' : 'GET',
      headers: { 'X-API-Key': key, 'Content-Type': 'application/json' },
      ...(options?.body ? { body: JSON.stringify(options.body) } : {}),
      redirect: 'error', signal: AbortSignal.timeout(15000), cache: 'no-store',
    });
    if (!response.ok) {
      const messages: Record<number, string> = {
        401: 'A chave da interface não corresponde à chave do motor. Verifique a configuração no EasyPanel.',
        404: 'Execução expirada ou não encontrada. Os resultados ficam disponíveis por 30 minutos.',
        409: 'O crawling ainda está em andamento.',
        422: 'O motor recusou os parâmetros. Use um domínio público e revise os limites.',
        503: 'O motor está ocupado. Tente novamente após a expiração das execuções.',
      };
      return { ok: false, message: messages[response.status] ?? `O motor não respondeu corretamente (HTTP ${response.status}).` };
    }
    return { ok: true, value: (options?.text ? await response.text() : await response.json()) as T };
  } catch {
    return { ok: false, message: 'Não foi possível acessar o motor. Verifique o domínio HTTPS e os registros do serviço no EasyPanel.' };
  }
}
