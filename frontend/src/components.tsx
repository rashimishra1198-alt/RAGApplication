import type { Analysis, Evidence, Impact, Risk } from './api';
import { sourceUrl } from './api';

export function ErrorNotice({ error }: { error: string }) {
  return error ? <div className="notice error" role="alert">{error}</div> : null;
}

export function RiskBadge({ risk }: { risk: Risk }) {
  return <span className={`badge ${risk.toLowerCase()}`}>{risk.replaceAll('_', ' ')}</span>;
}

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  return <section aria-label="Supporting evidence">
    <h3>Supporting evidence <span className="count">{evidence.length}</span></h3>
    {!evidence.length && <p className="muted">No accepted supporting evidence.</p>}
    {evidence.map(e => <details className="evidence" key={e.point_id} id={`evidence-${e.citation}`}>
      <summary><strong>[{e.citation}] {e.source}</strong>
        <span>v{e.version} / chunk {e.chunk_index} / cosine {e.similarity.toFixed(3)}</span></summary>
      <pre>{e.text}</pre>
      <a href={sourceUrl(e)} download>Download cited source version</a>
    </details>)}
  </section>;
}

function Impacts({ title, items }: { title: string; items: Impact[] }) {
  return <section><h3>{title} <span className="count">{items.length}</span></h3>
    {!items.length && <p className="muted">None supported by retrieved evidence.</p>}
    {items.map(i => <article className="impact" key={`${i.entity_id}-${i.citations.join()}`}>
      <strong>{i.entity_id}</strong><p>{i.title}</p><small>{i.reason}</small>
      <div className="citations">{i.citations.map(c => <a key={c} href={`#evidence-${c}`}>[{c}] </a>)}</div>
    </article>)}
  </section>;
}

export function AnalysisDetail({ report }: { report: Analysis }) {
  return <div className="analysis-result" data-testid="analysis-result">
    <section className="panel result-heading">
      <div><span className="eyebrow">RELEASE ASSESSMENT</span><h2>{report.release_id}</h2>
        <RiskBadge risk={report.risk_level} />
        <p>{report.change_description}</p><small>{new Date(report.created_at).toLocaleString()}</small></div>
      <div className="score"><strong>{report.risk_score ?? '--'}</strong><span>{report.risk_score === null ? 'Not assessed' : 'out of 100'}</span></div>
    </section>
    <section className="panel"><h3>Explainable risk breakdown</h3>
      {!report.score_breakdown.length && <p>Supporting evidence is insufficient. No risk score was calculated.</p>}
      {report.score_breakdown.map(f => <div className="factor" key={f.factor}>
        <div><strong>{f.factor.replaceAll('_', ' ')}</strong><span>{f.points} / {f.max_points}</span></div>
        <progress value={f.points} max={f.max_points || 1} />
        <small>{f.explanation} {f.citations.map(c => `[${c}]`).join(' ')}</small>
      </div>)}
    </section>
    <div className="grid-two panel">
      <Impacts title="Impacted requirements" items={report.impacted_requirements} />
      <Impacts title="Impacted APIs" items={report.impacted_apis} />
      <Impacts title="Impacted test cases" items={report.impacted_test_cases} />
      <Impacts title="Related defects" items={report.related_defects} />
    </div>
    <section className="panel"><h3>Release readiness recommendations</h3>
      <ul className="recommendations">{report.recommendations.map((r, i) => <li key={i}>
        <span className="eyebrow">{r.kind.replaceAll('_', ' ')}</span><p>{r.text}</p>
        <small>{r.citations.map(c => `[${c}]`).join(' ')}</small>
      </li>)}</ul>
      {report.limitations.map(l => <p className="muted" key={l}>{l}</p>)}
    </section>
    <div className="panel"><EvidenceList evidence={report.evidence} /></div>
  </div>;
}

export function HistoryTable({ items, open }: { items: Analysis[]; open: (id: string) => void }) {
  if (!items.length) return <div className="empty">No analyses yet. Submit a release change to get started.</div>;
  return <div className="table-scroll"><table><thead><tr><th>Release</th><th>Change</th><th>Risk</th><th>Score</th><th>Created</th><th>Details</th></tr></thead>
    <tbody>{items.map(r => <tr key={r.id}><td><strong>{r.release_id}</strong></td>
      <td>{r.change_description}</td><td><RiskBadge risk={r.risk_level} /></td><td>{r.risk_score ?? 'Not assessed'}</td>
      <td>{new Date(r.created_at).toLocaleDateString()}</td><td><button className="secondary" onClick={() => open(r.id)} aria-label={`View ${r.release_id}`}>View</button></td></tr>)}</tbody></table></div>;
}
