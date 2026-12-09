import type { LivenessResponse, ReadinessResponse } from '../types/health'
import { getJson } from './api'

export function fetchLiveness(signal?: AbortSignal): Promise<LivenessResponse> {
  return getJson<LivenessResponse>('/health', { signal })
}

/** Readiness returns 503 with a structured body when a dependency is down. */
export function fetchReadiness(signal?: AbortSignal): Promise<ReadinessResponse> {
  return getJson<ReadinessResponse>('/health/ready', { signal, acceptStatuses: [503] })
}
