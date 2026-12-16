import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { api, post } from './api';
import type { Analysis, Answer, Dashboard, DocumentInfo, Evaluation, Kind, Page } from './api';
import { AnalysisDetail, ErrorNotice, EvidenceList, HistoryTable } from './components';

const kinds: Kind[] = ['requirements', 'api_specs', 'test_cases', 'defects', 'release_notes', 'other'];
const tabs = ['Dashboard', 'Knowledge Base', 'RAG Assistant', 'Release Analysis', 'Analysis History', 'Evaluation'] as const;
type Tab = typeof tabs[number];
const message = (error: unknown) => error instanceof Error ? error.message : 'An unexpected error occurred.';

function useLoad<T>(path: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(n => n + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    api<T>(path, { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) setData(value);
    }).catch((err: unknown) => {
      if (!controller.signal.aborted) { setError(message(err)); setData(undefined); }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path, revision]);
  return { data, error, loading, reload };
}

function Overview({ open }: { open: (id: string) => void }) {
  const { data, error, loading, reload } = useLoad<Dashboard>('/dashboard');
  return <>
    <div className="section-heading"><div><h2>Release intelligence, grounded in evidence.</h2><p>Live totals from your stored release analyses and indexed documents.</p></div>
      <button className="secondary" onClick={reload}>Refresh</button></div>
    <ErrorNotice error={error} />
    {loading && <p role="status">Loading dashboard...</p>}
    {data && !loading && <>
      <div className="metrics">{[
        ['Total analyses', data.total_analyses], ['High risk', data.high],
        ['Medium risk', data.medium], ['Low risk', data.low],
        ['Insufficient evidence', data.insufficient_evidence], ['Documents indexed', data.documents_indexed],
      ].map(([label, value]) => <article className="metric" key={label}><span>{label}</span><strong>{value}</strong></article>)}</div>
      <section className="panel"><h3>Recent release analyses</h3><HistoryTable items={data.recent_analyses} open={open} /></section>
    </>}
    <section className="notice"><strong>Evidence first. Decisions remain yours.</strong>
      <p>Risk scores are calculated by Python rules, never by the LLM. Similarity suggests potential impact; human review is required.</p></section>
  </>;
}

function KnowledgeBase() {
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useLoad<Page<DocumentInfo>>(`/documents?offset=${offset}&limit=20`);
  const [file, setFile] = useState<File>();
  const [kind, setKind] = useState<Kind>('requirements');
  const [replacement, setReplacement] = useState<DocumentInfo>();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [notice, setNotice] = useState('');
  const [pendingDelete, setPendingDelete] = useState<string>();
  async function action(work: () => Promise<unknown>, success: string) {
    setBusy(true); setActionError(''); setNotice('');
    try { await work(); setNotice(success); reload(); }
    catch (err) { setActionError(message(err)); }
    finally { setBusy(false); }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file) return;
    const form = new FormData(); form.set('file', file); form.set('document_type', kind);
    void action(async () => {
      await api(replacement ? `/documents/${replacement.id}` : '/documents',
        { method: replacement ? 'PUT' : 'POST', body: form });
      setReplacement(undefined);
    }, 'Document indexed successfully.');
  }
  return <>
    <section className="panel"><h2>{replacement ? `Replace ${replacement.filename}` : 'Upload knowledge'}</h2>
      <p>PDF, DOCX, TXT, JSON, YAML/YML, Markdown, CSV. Maximum 5 MB; text-based PDFs only.</p>
      {replacement && <p>Choose a file with the same name. A successful replacement creates a new version; old citations remain traceable.</p>}
      <form onSubmit={submit} className="upload-form">
        <label>Document type<select value={kind} onChange={e => setKind(e.target.value as Kind)}>{kinds.map(k => <option key={k} value={k}>{k.replaceAll('_', ' ')}</option>)}</select></label>
        <label>Document file<input type="file" accept=".pdf,.docx,.txt,.json,.yaml,.yml,.md,.csv" required onChange={e => setFile(e.target.files?.[0])} /></label>
        <button disabled={busy || !file}>{busy ? 'Indexing...' : replacement ? 'Replace document' : 'Upload and index'}</button>
        {replacement && <button type="button" className="secondary" onClick={() => setReplacement(undefined)}>Cancel replacement</button>}
      </form>
      <button className="secondary" disabled={busy} onClick={() => void action(() => api('/documents/ingest', { method: 'POST' }), 'Synthetic demo documents indexed.')}>Index synthetic demo knowledge</button>
      <p className="muted">Demo documents are synthetic, not workplace data.</p>
      <ErrorNotice error={actionError} />{notice && <p className="notice success" role="status">{notice}</p>}
    </section>
    <section className="panel"><div className="section-heading"><h3>Document registry</h3><button className="secondary" onClick={reload}>Refresh</button></div>
      <ErrorNotice error={error} />{loading && <p role="status">Loading documents...</p>}
      {data && <><div className="table-scroll"><table><thead><tr><th>Source</th><th>Type</th><th>Version</th><th>Chunks</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>{data.items.map(d => <tr key={d.id}><td>{d.filename}</td><td>{d.document_type}</td><td>{d.version}</td><td>{d.chunks}</td><td><span className="badge low">{d.status}</span></td><td>
          <button className="secondary" disabled={busy} onClick={() => { setReplacement(d); setKind(d.document_type); }}>Replace</button>{' '}
          {pendingDelete === d.id ? <><button className="danger" disabled={busy} onClick={() => void action(async () => { await api(`/documents/${d.id}`, { method: 'DELETE' }); setPendingDelete(undefined); }, 'Document removed from active retrieval.')}>Confirm deletion</button>{' '}<button className="secondary" onClick={() => setPendingDelete(undefined)}>Cancel</button></> :
            <button className="danger" disabled={busy} onClick={() => setPendingDelete(d.id)} aria-label={`Delete ${d.filename}`}>Delete</button>}
        </td></tr>)}</tbody></table></div>
        {!data.total && <div className="empty">No documents indexed. Upload a document or index the synthetic demo knowledge.</div>}
        <Pagination offset={offset} total={data.total} setOffset={setOffset} />
      </>}
    </section>
  </>;
}

function Assistant() {
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<Answer>();
  const [asked, setAsked] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(''); setAnswer(undefined); setAsked(question);
    try { setAnswer(await api<Answer>('/rag/ask', post({ question }))); }
    catch (err) { setError(message(err)); }
    finally { setBusy(false); }
  }
  return <section className="panel assistant"><h2>Ask your knowledge base</h2><p>Answers use local Ollama and accepted evidence. Unsupported model output is rejected.</p>
    <form onSubmit={submit}><label>Question<textarea required minLength={3} maxLength={2000} value={question} onChange={e => setQuestion(e.target.value)} placeholder="What happens when a refund request is submitted twice?" /></label>
      <button disabled={busy}>{busy ? 'Retrieving and generating...' : 'Ask ReleaseGuard'}</button></form>
    <ErrorNotice error={error} />
    {answer && <><div className="chat-user">{asked}</div><div className="chat-answer"><span className="eyebrow">RELEASEGUARD / {answer.status.replaceAll('_', ' ')}</span><p>{answer.answer}</p></div><EvidenceList evidence={answer.retrieved_evidence.length ? answer.retrieved_evidence : answer.sources} /></>}
  </section>;
}

function ReleaseForm() {
  const [releaseId, setReleaseId] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState('medium');
  const [service, setService] = useState('');
  const [report, setReport] = useState<Analysis>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(''); setReport(undefined);
    try { setReport(await api<Analysis>('/releases/analyze', post({
      release_id: releaseId, change_description: description,
      change_severity: severity, service_name: service.trim() || null,
    }))); } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }
  return <>
    <section className="panel"><h2>Analyze a release change</h2><p>Retrieve evidence, identify potential impact, and calculate a reproducible risk score.</p>
      <form onSubmit={submit}>
        <div className="grid-two"><label>Release ID<input required maxLength={100} value={releaseId} onChange={e => setReleaseId(e.target.value)} placeholder="REL-2026-001" /></label>
          <label>Change severity<select value={severity} onChange={e => setSeverity(e.target.value)}>{['low', 'medium', 'high', 'critical'].map(s => <option key={s}>{s}</option>)}</select></label></div>
        <label>Changed service (optional exact metadata filter)<input maxLength={100} value={service} onChange={e => setService(e.target.value)} placeholder="Leave blank to search all indexed services" /></label>
        <label>Change description<textarea required minLength={10} maxLength={2000} value={description} onChange={e => setDescription(e.target.value)} placeholder="Update refund API duplicate-request handling to prevent multiple refunds for the same transaction." /></label>
        <button disabled={busy}>{busy ? 'Analyzing evidence...' : 'Analyze release'}</button>
        {busy && <p role="status">Retrieving relevant sources and calculating deterministic factors...</p>}
      </form><ErrorNotice error={error} />
    </section>
    {report && <AnalysisDetail report={report} />}
  </>;
}

function Pagination({ offset, total, setOffset }: { offset: number; total: number; setOffset: (n: number) => void }) {
  return <div className="pagination"><span>{total} records</span><button className="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</button>
    <button className="secondary" disabled={offset + 20 >= total} onClick={() => setOffset(offset + 20)}>Next</button></div>;
}

function History({ open }: { open: (id: string) => void }) {
  const [search, setSearch] = useState('');
  const [risk, setRisk] = useState('');
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useLoad<Page<Analysis>>(`/releases?offset=${offset}&search=${encodeURIComponent(search)}${risk ? `&risk_level=${risk}` : ''}`);
  return <section className="panel"><h2>Analysis history</h2>
    <div className="grid-two"><label>Search descriptions<input value={search} onChange={e => { setSearch(e.target.value); setOffset(0); }} /></label>
      <label>Risk filter<select value={risk} onChange={e => { setRisk(e.target.value); setOffset(0); }}><option value="">All levels</option>{['LOW', 'MEDIUM', 'HIGH', 'INSUFFICIENT_EVIDENCE'].map(r => <option key={r}>{r}</option>)}</select></label></div>
    <ErrorNotice error={error} />{loading && <p role="status">Loading history...</p>}
    {data && !loading && <><HistoryTable items={data.items} open={open} /><Pagination offset={offset} total={data.total} setOffset={setOffset} /></>}
  </section>;
}

function StoredAnalysis({ id }: { id: string }) {
  const { data, error, loading } = useLoad<Analysis>(`/releases/${id}`);
  return <><ErrorNotice error={error} />{loading && <p role="status">Loading saved analysis...</p>}{data && <AnalysisDetail report={data} />}</>;
}

function Evaluations() {
  const { data, error, loading, reload } = useLoad<Page<Evaluation>>('/evaluations');
  return <section className="panel"><div className="section-heading"><h2>Evaluation runs</h2><button className="secondary" onClick={reload}>Refresh</button></div>
    <p>Run the documented local evaluation command to persist measured results. No scores are fabricated.</p>
    <ErrorNotice error={error} />{loading && <p role="status">Loading evaluations...</p>}
    {data?.items.map(r => <details className="evidence" key={r.id}><summary>{new Date(r.created_at).toLocaleString()} / {r.id}</summary><pre>{JSON.stringify(r.report, null, 2)}</pre></details>)}
    {data?.total === 0 && <div className="empty">No evaluation runs recorded yet.</div>}
  </section>;
}

export default function App() {
  const [tab, setTab] = useState<Tab>('Dashboard');
  const [selected, setSelected] = useState<string>();
  const open = (id: string) => { setSelected(id); setTab('Analysis History'); };
  return <div className="app-shell">
    <aside><a className="brand" href="#dashboard" onClick={() => { setTab('Dashboard'); setSelected(undefined); }}><span className="brand-icon">RG</span><span>ReleaseGuard <b>AI</b><small>Release confidence, explained.</small></span></a>
      <div className="eyebrow nav-label">WORKSPACE</div><nav aria-label="Main navigation">{tabs.map((t, i) =>
        <button key={t} className={tab === t ? 'active' : ''} aria-current={tab === t ? 'page' : undefined} onClick={() => { setTab(t); setSelected(undefined); }}><span className="nav-number">0{i + 1}</span>{t}</button>)}</nav>
      <div className="sidebar-note"><strong>Local-first AI</strong><p>Ollama + Qdrant<br />Evidence-backed decisions</p><small>Portfolio / single-user deployment</small></div>
    </aside>
    <main><header><div><span className="eyebrow">RELEASE RISK & TEST IMPACT</span><h1>{selected ? 'Analysis detail' : tab}</h1></div><a className="api-link" href="/docs" target="_blank" rel="noreferrer">API documentation ↗</a></header>
      <div className="content">{tab === 'Dashboard' && <Overview open={open} />}{tab === 'Knowledge Base' && <KnowledgeBase />}
        {tab === 'RAG Assistant' && <Assistant />}{tab === 'Release Analysis' && <ReleaseForm />}
        {tab === 'Analysis History' && (selected ? <><button className="secondary back" onClick={() => setSelected(undefined)}>Back to history</button><StoredAnalysis id={selected} /></> : <History open={open} />)}
        {tab === 'Evaluation' && <Evaluations />}</div>
      <footer>ReleaseGuard AI · Deterministic scoring · Traceable evidence · Human-reviewed release decisions</footer>
    </main>
  </div>;
}
