/** Mirrors backend/app/api/routes/health.py response models. */

export interface LivenessResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
  timestamp: string
}

export interface ComponentStatus {
  status: 'ok' | 'unavailable'
}

export interface ReadinessResponse {
  status: 'ok' | 'degraded'
  checks: Record<string, ComponentStatus>
  timestamp: string
}
