import type {
  HypothesisDetail,
  HypothesisListItem,
  HypothesisUpdate,
  LinkRole,
  LinkTarget,
  Note,
  NoteKind,
  Report,
} from '../types/casework'
import { getJson, sendJson } from './api'

const enc = encodeURIComponent

export function listHypotheses(caseId: string, signal?: AbortSignal): Promise<HypothesisListItem[]> {
  return getJson<HypothesisListItem[]>(`/investigations/${enc(caseId)}/hypotheses`, { signal })
}

export function createHypothesis(
  caseId: string,
  body: { title: string; description: string; alternative_explanations: string },
): Promise<HypothesisDetail> {
  return sendJson<HypothesisDetail>('POST', `/investigations/${enc(caseId)}/hypotheses`, body)
}

export function fetchHypothesis(id: string, signal?: AbortSignal): Promise<HypothesisDetail> {
  return getJson<HypothesisDetail>(`/hypotheses/${enc(id)}`, { signal })
}

export function updateHypothesis(id: string, body: HypothesisUpdate): Promise<HypothesisDetail> {
  return sendJson<HypothesisDetail>('PATCH', `/hypotheses/${enc(id)}`, body)
}

export function addHypothesisLink(
  id: string,
  body: { role: LinkRole; target_type: LinkTarget; target_id: string; rationale: string },
): Promise<HypothesisDetail> {
  return sendJson<HypothesisDetail>('POST', `/hypotheses/${enc(id)}/links`, body)
}

export function removeHypothesisLink(id: string, linkId: string): Promise<HypothesisDetail> {
  return sendJson<HypothesisDetail>('DELETE', `/hypotheses/${enc(id)}/links/${enc(linkId)}`)
}

export function listNotes(caseId: string, signal?: AbortSignal): Promise<Note[]> {
  return getJson<Note[]>(`/investigations/${enc(caseId)}/notes`, { signal })
}

export function addNote(caseId: string, body: { kind: NoteKind; body: string; hypothesis_id?: string | null }): Promise<Note> {
  return sendJson<Note>('POST', `/investigations/${enc(caseId)}/notes`, body)
}

export function listReports(caseId: string, signal?: AbortSignal): Promise<Report[]> {
  return getJson<Report[]>(`/investigations/${enc(caseId)}/reports`, { signal })
}

export function generateReport(caseId: string): Promise<Report> {
  return sendJson<Report>('POST', `/investigations/${enc(caseId)}/reports`)
}

export function reportViewUrl(id: string): string {
  return `/api/reports/${enc(id)}/html`
}

export function reportDownloadUrl(id: string): string {
  return `/api/reports/${enc(id)}/html?download=true`
}
