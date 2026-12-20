import { createFileRoute, useNavigate } from '@tanstack/react-router';
import { useServerFn } from '@tanstack/react-start';
import { queryOptions, useMutation, useQuery, useQueryClient, useSuspenseQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { ArrowDownToLine, ArrowRight, Braces, Check, ChevronRight, CircleHelp, Copy, FileCode2, FileText, Globe2, Info, LoaderCircle, LockKeyhole, ScanSearch, Settings2, ShieldCheck, Terminal, X } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { Switch } from '@/components/ui/switch';
import { Slider } from '@/components/ui/slider';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { getConnection, getCrawlDocuments, getCrawlMarkdown, getCrawlStatus, startCrawl } from '@/lib/crawler.functions';
import { crawlInput } from '@/lib/crawler';
import { downloadMarkdown } from '@/lib/download';
import type { CrawlStatus } from '@/lib/crawler';

const connectionOptions = queryOptions({ queryKey: ['engine-connection'], queryFn: () => getConnection(), staleTime: 30000 });
export const Route = createFileRoute('/')({
  validateSearch: (search: Record<string, unknown>): { tab?: 'markdown' | 'api' } => ({ ...(search['tab'] === 'api' ? { tab: 'api' as const } : {}) }),
  loader: ({ context }) => context.queryClient.ensureQueryData(connectionOptions),
  head: () => ({ meta: [
    { title: 'Agente Secreto Crawler — Websites em Markdown' },
    { name: 'description', content: 'Extraia o conteúdo de websites em Markdown com crawling próprio e integração HTTP para o n8n.' },
    { property: 'og:title', content: 'Agente Secreto Crawler' },
    { property: 'og:description', content: 'Do website ao Markdown. Uma ferramenta de extração da Agente Secreto.' },
    { property: 'og:type', content: 'website' }, { name: 'twitter:card', content: 'summary_large_image' },
  ] }),
  component: CrawlerPage,
  errorComponent: () => <main className="fallback"><h1>Não foi possível abrir a ferramenta.</h1><a href="/">Tentar novamente</a></main>,
  notFoundComponent: () => <main className="fallback"><h1>Página não encontrada.</h1><a href="/">Abrir o crawler</a></main>,
});

function CrawlerPage() {
  const connection = useSuspenseQuery(connectionOptions).data;
  const client = useQueryClient();
  const navigate = useNavigate({ from: '/' });
  const { tab = 'markdown' } = Route.useSearch();
  const start = useServerFn(startCrawl);
  const statusFn = useServerFn(getCrawlStatus);
  const markdownFn = useServerFn(getCrawlMarkdown);
  const documentsFn = useServerFn(getCrawlDocuments);
  const [url, setUrl] = useState('');
  const [subdomains, setSubdomains] = useState(false);
  const [depth, setDepth] = useState(3);
  const [pages, setPages] = useState('50');
  const [job, setJob] = useState<CrawlStatus | null>(null);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState('all');
  const [preview, setPreview] = useState(false);
  const [copied, setCopied] = useState(false);
  const [help, setHelp] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => { setHydrated(true); }, []);

  const mutation = useMutation({ mutationFn: start, onSuccess: (result) => {
    if (result.ok) { setJob(result.value); setSelected('all'); setError(''); }
    else setError(result.message);
  }, onError: () => setError('Não foi possível iniciar. Confira o domínio e a conexão com o motor.') });
  const statusQuery = useQuery({ queryKey: ['crawl-status', job?.id], enabled: !!job,
    queryFn: () => statusFn({ data: { id: job!.id } }),
    refetchInterval: (query) => {
      const data = query.state.data;
      return data && (!data.ok || ['completed', 'failed'].includes(data.value.status)) ? false : 2000;
    }, retry: false, refetchOnWindowFocus: false,
  });
  const status = statusQuery.data?.ok ? statusQuery.data.value : job;
  const busy = mutation.isPending || !!status && ['queued', 'running'].includes(status.status);
  const finished = !!status && ['completed', 'failed'].includes(status.status);
  const markdownQuery = useQuery({ queryKey: ['crawl-markdown', job?.id], enabled: finished,
    queryFn: () => markdownFn({ data: { id: job!.id } }), retry: false });
  const docsQuery = useQuery({ queryKey: ['crawl-documents', job?.id], enabled: finished,
    queryFn: () => documentsFn({ data: { id: job!.id } }), retry: false });
  const docs = docsQuery.data?.ok ? docsQuery.data.value : [];
  const consolidated = markdownQuery.data?.ok ? markdownQuery.data.value : '';
  const markdown = selected === 'all' ? consolidated : docs.find((d) => d.url === selected)?.markdown ?? '';
  const retrievalError = statusQuery.data && !statusQuery.data.ok ? statusQuery.data.message
    : markdownQuery.data && !markdownQuery.data.ok ? markdownQuery.data.message
    : docsQuery.data && !docsQuery.data.ok ? docsQuery.data.message
    : statusQuery.isError || markdownQuery.isError || docsQuery.isError ? 'Não foi possível recuperar o resultado. Verifique a conexão e tente atualizar o status.' : '';

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const parsed = crawlInput.safeParse({ url, include_subdomains: subdomains, max_depth: depth, max_pages: Number(pages) });
    if (!parsed.success) { setError('Informe um domínio válido e um limite entre 1 e 500 páginas.'); return; }
    setError('');
    if (connection.state !== 'ready') { setError(connection.message); return; }
    setJob(null); mutation.mutate({ data: parsed.data });
  }
  async function copy() {
    try { await navigator.clipboard.writeText(markdown); setCopied(true); setTimeout(() => setCopied(false), 2000); }
    catch { setError('Não foi possível copiar. Você pode selecionar o texto ou baixar o arquivo.'); }
  }
  const ready = connection.state === 'ready';

  return <div className="app-shell">
    <header className="site-header">
      <a className="brand" href="/" aria-label="Agente Secreto Crawler, início"><span className="brand-symbol"><ScanSearch size={23} strokeWidth={1.7} /></span><span>agente secreto<span className="brand-divider">/</span><span className="brand-product">crawler</span></span></a>
      <button className="header-link" onClick={() => { navigate({ to: '/', search: { tab: 'api' } }); }}><Braces size={16} /> API & n8n <ArrowRight size={14} /></button>
    </header>
    <main className="workspace">
      <section className="intro">
        <div><h1>Seu website.<br className="mobile-break" /> Em <span>Markdown.</span></h1><p>Explore páginas, extraia o que importa e conecte ao seu próximo fluxo.</p></div>
        <span className="purpose-badge"><ScanSearch size={15} /> Crawling independente</span>
      </section>
      <div className="workbench">
        <section className="config-panel panel" aria-labelledby="config-title">
          <div className="panel-title"><span className="title-icon"><Settings2 size={18} /></span><h2 id="config-title">Configurar crawling</h2><button className="icon-button" aria-label="Ajuda sobre o crawling" aria-expanded={help} onClick={() => setHelp(!help)}><CircleHelp size={17} /></button></div>
          {help && <div className="help-box">Informe um domínio público que você está autorizado a analisar. O motor respeita robots.txt e não acessa páginas protegidas. A profundidade conta links a partir da página inicial (nível 0).</div>}
          <form onSubmit={submit}>
            <div className="domain-block"><label htmlFor="domain">Domínio do website</label><div className="domain-input"><Globe2 size={18} /><input id="domain" placeholder="https://exemplo.com.br" value={url} onChange={(e) => setUrl(e.target.value)} disabled={busy} autoComplete="url" spellCheck={false} required aria-describedby="domain-hint" /></div><p id="domain-hint" className="field-hint">Informe a URL inicial. Nós cuidamos dos links internos.</p></div>
            <div className="config-row"><div><label htmlFor="subdomains">Incluir subdomínios</label><p>Explorar também os subdomínios deste endereço.</p></div><Switch id="subdomains" checked={subdomains} onCheckedChange={setSubdomains} disabled={busy} aria-label="Incluir subdomínios" /></div>
            <div className="depth-block"><div className="field-heading"><label id="depth-label">Profundidade máxima</label><span className="number-badge">{depth} <span>níveis</span></span></div><Slider value={[depth]} min={1} max={10} step={1} onValueChange={(v) => setDepth(v[0] ?? 3)} disabled={busy} aria-labelledby="depth-label" /><div className="range-labels"><span>1 nível</span><span>10 níveis</span></div></div>
            <div className="pages-row"><div><label htmlFor="max-pages">Limite de páginas</label><p>Máximo de páginas a processar.</p></div><div className="pages-input"><input type="number" id="max-pages" min="1" max="500" value={pages} onChange={(e) => setPages(e.target.value)} disabled={busy} required /><span>páginas</span></div></div>
            <div className="fixed-options"><div><span><Terminal size={15} /> Renderização JavaScript</span><span className="small-tag">Automática</span></div><div><span><FileText size={15} /> Formato de saída</span><span className="format-label">Markdown <span>.md</span></span></div></div>
            <button className="start-button" type="submit" disabled={busy || !hydrated}>{busy ? <><LoaderCircle size={17} className="spin" /> CRAWLING EM ANDAMENTO</> : <><ScanSearch size={18} /> INICIAR CRAWLING <ArrowRight size={17} /></>}</button>
            <p className="privacy-note"><ShieldCheck size={13} /> robots.txt respeitado. Sem histórico permanente.</p>
          </form>
          {(error || retrievalError) && <div className="error-box" role="alert"><Info size={16} /><span>{error || retrievalError}</span><button className="icon-button" aria-label="Fechar aviso" onClick={() => setError('')}><X size={14} /></button></div>}
          <div className={`connection-box ${ready ? 'connected' : ''}`}><div><span className="status-dot" /><strong>{ready ? 'Motor conectado' : connection.state === 'unconfigured' ? 'Aguardando conexão do motor' : 'Motor indisponível'}</strong><button className="text-button" disabled={busy} onClick={() => client.invalidateQueries({ queryKey: ['engine-connection'] })}>Verificar</button></div><p>{ready ? `Extração HTTP ativa${connection.browser ? ' · Chromium disponível' : ' · Chromium não habilitado'}.` : 'Hospede o motor Python no EasyPanel e configure a conexão. Nenhum resultado será simulado.'}</p></div>
        </section>
        <section className="output-panel panel" aria-label="Resultado do crawling">
          <Tabs value={tab} onValueChange={(value) => navigate({ to: '/', search: value === 'api' ? { tab: 'api' } : {} })}>
            <div className="output-toolbar"><TabsList className="output-tabs"><TabsTrigger value="markdown"><FileCode2 size={16} /> Markdown</TabsTrigger><TabsTrigger value="api"><Braces size={16} /> API & n8n</TabsTrigger></TabsList><span className="output-type">{tab === 'api' ? 'HTTP / REST' : '.md'}</span></div>
            <TabsContent value="markdown" className="output-content">
              {status ? <>
                <div className="execution"><div className="execution-title"><span className="mono truncate">{status.url}</span><span className={`execution-state ${finished ? 'finished' : ''}`}>{status.status === 'completed' ? 'Concluído' : status.status === 'failed' ? 'Interrompido' : status.status === 'queued' ? 'Na fila' : 'Explorando'}</span></div><div className="execution-stats"><div><strong>{status.found}</strong><span>Encontradas</span></div><div><strong>{status.processed}</strong><span>Extraídas</span></div><div><strong>{status.errors}</strong><span>Com erro</span></div></div><progress value={status.progress} max={100} aria-label="Progresso das páginas descobertas" /><p className="field-hint">{busy ? `${status.attempted} de ${status.found} páginas descobertas verificadas. Novos links podem ampliar a fila.` : `${status.processed} documentos extraídos · ${status.skipped} páginas ignoradas`}</p>{status.current_url && <p className="current-url mono">{status.current_url}</p>}</div>
                {busy ? <div className="loading-output"><LoaderCircle size={25} className="spin" /><h3>Explorando o website</h3><p>O motor continua trabalhando mesmo se esta aba for fechada.</p></div> : markdown ? <>
                  <div className="result-tools"><Select value={selected} onValueChange={setSelected}><SelectTrigger aria-label="Documento Markdown"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="all">Todas as páginas ({status.processed})</SelectItem>{docs.map((d) => <SelectItem key={d.url} value={d.url}>{d.title}</SelectItem>)}</SelectContent></Select><button className="icon-button" aria-label={copied ? 'Markdown copiado' : 'Copiar Markdown'} onClick={copy}>{copied ? <Check size={17} /> : <Copy size={17} />}</button></div>
                  <div className="view-tools"><button className={`text-button ${preview ? 'selected' : ''}`} onClick={() => setPreview(!preview)}>{preview ? 'Ver código Markdown' : 'Visualizar Markdown'}</button><button className="download-button" onClick={() => downloadMarkdown(markdown, 'agente-secreto-crawl.md').catch(() => setError('Não foi possível baixar. Tente copiar o Markdown.'))}><ArrowDownToLine size={14} /> Baixar .md</button></div>
                  {preview ? <article className="markdown-preview"><ReactMarkdown>{markdown}</ReactMarkdown></article> : <pre className="markdown-code">{markdown}</pre>}
                </> : <div className="loading-output"><FileText size={28} /><h3>{markdownQuery.isFetching ? 'Recebendo o Markdown' : 'Nenhuma página extraída'}</h3><p>{markdownQuery.isFetching ? 'Recuperando o conteúdo real do motor.' : 'Confira os avisos e erros abaixo antes de tentar novamente.'}</p></div>}
                {(status.warnings.length > 0 || status.error_details.length > 0) && <details className="run-details"><summary>Avisos e detalhes da execução ({status.warnings.length + status.errors})</summary>{status.warnings.map((w, i) => <p key={i}>{w}</p>)}{status.error_details.map((d, i) => <p key={i}><strong>{d.url}</strong><br />{d.message}</p>)}</details>}
              </> : <div className="empty-output"><div className="document-illustration" aria-hidden="true"><FileCode2 size={39} strokeWidth={1.2} /><span className="document-corner"><ScanSearch size={18} /></span></div><h3>O próximo passo é extrair.</h3><p>Configure o domínio e inicie o crawling.<br />O conteúdo do website aparecerá aqui,<br />organizado e pronto para usar.</p><div className="empty-flow"><span><Globe2 size={14} /> Website</span><ChevronRight size={12} /><span><FileText size={14} /> Markdown</span><ChevronRight size={12} /><span><Braces size={14} /> n8n</span></div></div>}
            </TabsContent>
            <TabsContent value="api" className="api-content"><div className="api-heading"><Braces size={23} /><h3>Do crawler ao seu fluxo.</h3><p>Use o nó <strong>HTTP Request</strong> do n8n para iniciar e recuperar uma extração.</p></div><div className="api-auth"><LockKeyhole size={15} /><span>Envie <code>X-API-Key</code> em todas as chamadas. A chave fica no servidor, nunca nesta página.</span></div><div className="endpoint"><span className="method post">POST</span><code>/crawl</code><span>Iniciar execução</span></div><pre className="api-code">{`{\n  "url": "https://exemplo.com.br",\n  "include_subdomains": false,\n  "max_depth": 3,\n  "max_pages": 50\n}`}</pre><p className="example-note">Exemplo de requisição, não de resultado.</p><div className="endpoint"><span className="method post">POST</span><code>/crawl/sync</code><span>Uma chamada: espera e devolve o Markdown</span></div><div className="endpoint"><span className="method">GET</span><code>/crawl/{'{id}'}</code><span>Status e progresso</span></div><div className="endpoint"><span className="method">GET</span><code>/crawl/{'{id}'}/results</code><span>Documentos em JSON</span></div><div className="endpoint"><span className="method">GET</span><code>/crawl/{'{id}'}/markdown</code><span>Markdown consolidado</span></div><div className="n8n-note"><Info size={16} /><p>Consulte o status até <code>completed</code> ou <code>failed</code>, depois recupere os resultados. JSON paginado com <code>offset</code> e <code>limit</code>. Resultados expiram em 30 minutos e se perdem quando o motor reinicia.</p></div><a className="doc-link" href="https://easypanel.io/docs/services/app" target="_blank" rel="noreferrer">Documentação de hospedagem EasyPanel <ArrowRight size={14} /></a></TabsContent>
          </Tabs>
          <div className="output-footer"><span className="status-dot neutral" /><span>{status ? busy ? 'Extração real em andamento' : 'Resultados temporários · sem histórico' : 'Aguardando sua primeira extração'}</span><span className="mono">UTF-8</span></div>
        </section>
      </div>
      <div className="workspace-note"><ShieldCheck size={16} /><p>Somente conteúdo público. Sem contornar autenticação, CAPTCHAs ou paywalls.</p></div>
    </main>
    <footer className="site-footer"><span>Uma ferramenta da <strong>Agente Secreto.</strong></span><span>Menos ruído. Mais conteúdo.</span></footer>
  </div>;
}
