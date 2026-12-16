export type Risk = 'LOW' | 'MEDIUM' | 'HIGH' | 'INSUFFICIENT_EVIDENCE';
export type Kind = 'requirements' | 'api_specs' | 'test_cases' | 'defects' | 'release_notes' | 'other';
export interface Evidence {
  citation: string; point_id: string; document_id: string; version: number;
  source: string; record_id: string | null; chunk_index: number;
  category: Kind; text: string; similarity: number; retrieval_score: number;
}
export interface Impact {
  entity_id: string; title: string; category: string; reason: string; citations: string[];
}
export interface Analysis {
  id: string; release_id: string; created_at: string; change_description: string;
  change_severity: string; risk_score: number | null; risk_level: Risk;
  score_breakdown: { factor: string; points: number; max_points: number; explanation: string; citations: string[] }[];
  evidence: Evidence[]; impacted_requirements: Impact[]; impacted_apis: Impact[];
  impacted_test_cases: Impact[]; related_defects: Impact[];
  recommendations: { text: string; citations: string[]; kind: string }[];
  limitations: string[];
}
export interface DocumentInfo {
  id: string; filename: string; document_type: Kind; version: number;
  status: string; chunks: number; checksum: string; created_at: string;
}
export interface Page<T> { items: T[]; total: number; offset: number; limit: number }
export interface Dashboard {
  total_analyses: number; high: number; medium: number; low: number;
  insufficient_evidence: number; documents_indexed: number; recent_analyses: Analysis[];
}
export interface Answer { answer: string; sources: Evidence[]; retrieved_evidence: Evidence[]; status: 'ANSWERED' | 'INSUFFICIENT_EVIDENCE' }
export interface Evaluation { id: string; created_at: string; report: Record<string, unknown> }

const base = import.meta.env.VITE_API_BASE || '/api/v1';

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${base}${path}`, init);
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    let message = `Request failed (${response.status}).`;
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    }
    throw new Error(message);
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}

export function post(body: unknown): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

export function sourceUrl(e: Evidence): string {
  return `${base}/documents/${encodeURIComponent(e.document_id)}/versions/${e.version}`;
}
