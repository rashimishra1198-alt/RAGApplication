import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';

const base = process.env.RELEASEGUARD_API_URL;
if (!base) throw new Error('Set RELEASEGUARD_API_URL to the isolated synthetic backend /api/v1 URL.');

test('managed document, release, citations, replacement and deletion', async ({ request }) => {
  const filename = `refund-${randomUUID()}.json`;
  const content = Buffer.from(JSON.stringify([{
    requirement_id: 'REQ-AUTO-001', title: 'Reject duplicate refunds',
    description: 'Duplicate refunds return HTTP 409.', criticality: 'critical',
  }]));
  const upload = await request.post(`${base}/documents`, {
    multipart: { document_type: 'requirements', file: { name: filename, mimeType: 'application/json', buffer: content } },
  });
  expect(upload.status()).toBe(201);
  const document = await upload.json();
  try {
    const duplicate = await request.post(`${base}/documents`, {
      multipart: { document_type: 'requirements', file: { name: filename, mimeType: 'application/json', buffer: content } },
    });
    expect(duplicate.status()).toBe(409);
    const analysis = await request.post(`${base}/releases/analyze`, {
      data: { release_id: 'AUTO-REFUND', change_description: 'Change duplicate refund validation' },
    });
    expect(analysis.status()).toBe(201);
    const report = await analysis.json();
    expect(report.risk_score).toBeGreaterThanOrEqual(0);
    expect(report.risk_score).toBeLessThanOrEqual(100);
    expect(report.impacted_requirements.some((r: { entity_id: string }) => r.entity_id === 'REQ-AUTO-001')).toBeTruthy();
    expect((await request.get(`${base}/releases/${report.id}`)).status()).toBe(200);

    const unrelated = await request.post(`${base}/releases/analyze`, {
      data: { release_id: 'AUTO-AVATAR', change_description: 'Change avatar image cropping in user profile UI' },
    });
    expect(await unrelated.json()).toMatchObject({
      risk_level: 'INSUFFICIENT_EVIDENCE', risk_score: null, evidence: [],
    });
    const answer = await request.post(`${base}/rag/ask`, { data: { question: 'What happens with duplicate refunds?' } });
    expect(answer.status()).toBe(200);
    const body = await answer.json();
    expect(body.status).toBe('ANSWERED');
    expect(body.sources.length).toBeGreaterThan(0);
    const valid = new Set(body.sources.map((s: { citation: string }) => s.citation));
    for (const match of body.answer.matchAll(/\[(S\d+)\]/g)) expect(valid.has(match[1])).toBeTruthy();

    const replacement = await request.put(`${base}/documents/${document.id}`, {
      multipart: { document_type: 'requirements', file: {
        name: filename, mimeType: 'application/json',
        buffer: Buffer.from('[{"requirement_id":"REQ-AUTO-001","description":"Updated refund returns HTTP 409."}]'),
      } },
    });
    expect(replacement.status()).toBe(200);
    expect((await replacement.json()).version).toBe(2);
  } finally {
    expect((await request.delete(`${base}/documents/${document.id}`)).status()).toBe(204);
  }
});

test('invalid input and unavailable evidence are explicit', async ({ request }) => {
  expect((await request.post(`${base}/releases/analyze`, { data: {} })).status()).toBe(422);
  expect((await request.post(`${base}/rag/ask`, { data: { question: '   ' } })).status()).toBe(422);
  const invalid = await request.post(`${base}/documents`, {
    multipart: { file: { name: 'invalid.exe', mimeType: 'application/octet-stream', buffer: Buffer.from('invalid') } },
  });
  expect(invalid.status()).toBe(400);
  expect((await request.get(`${base}/dashboard`)).status()).toBe(200);
  const health = new URL(base);
  health.pathname = '/health';
  expect((await request.get(health.toString())).status()).toBe(200);
});
