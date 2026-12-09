import type { StatusTone } from '../../components/StatusBadge'
import { MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS } from '../../services/evidence'
import type { IntegrityStatus, ProcessingStatus, SourceType, TimezoneBasis } from '../../types/evidence'

export const SOURCE_TYPE_LABELS: Record<SourceType, string> = {
  cloud_audit: 'Cloud audit log',
  authentication_log: 'Authentication log',
  endpoint_log: 'Endpoint activity',
  browser_history: 'Browser history',
  network_log: 'Network / proxy log',
  email: 'Email records',
  application_log: 'Application log',
  other: 'Other',
}

export const PROCESSING_META: Record<ProcessingStatus, { label: string; tone: StatusTone }> = {
  stored: { label: 'Stored, not processed', tone: 'pending' },
  processed: { label: 'Processed', tone: 'ok' },
  processed_with_warnings: { label: 'Processed with warnings', tone: 'warning' },
  failed: { label: 'Parsing failed', tone: 'critical' },
}

export const INTEGRITY_META: Record<IntegrityStatus, { label: string; tone: StatusTone; icon: string }> = {
  verified: { label: 'SHA-256 verified', tone: 'ok', icon: '✓' },
  mismatch: { label: 'Hash mismatch', tone: 'critical', icon: '✕' },
  unavailable: { label: 'Original unavailable', tone: 'critical', icon: '?' },
}

export const BASIS_META: Record<TimezoneBasis, { label: string; tone: StatusTone; help: string }> = {
  explicit_offset: { label: 'Offset in record', tone: 'ok', help: 'The source record states its UTC offset.' },
  declared_offset: {
    label: 'Declared offset',
    tone: 'warning',
    help: 'No offset in the record; the investigator-declared offset was applied.',
  },
  unknown: {
    label: 'Timezone unknown',
    tone: 'critical',
    help: 'No offset anywhere: the true UTC time lies within a 26-hour window.',
  },
  missing: { label: 'No timestamp', tone: 'neutral', help: 'The record has no timestamp.' },
  unparseable: {
    label: 'Unparsed timestamp',
    tone: 'critical',
    help: 'A timestamp is present but not in a supported format; it was not interpreted.',
  },
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`
}

/** Full-precision UTC timestamp, explicitly labelled. */
export function formatUtcSeconds(iso: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return `${date.toISOString().replace('T', ' ').replace(/\.000Z$/, 'Z').replace(/Z$/, ' UTC')}`
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return 'unknown'
  if (seconds < 1) return `${Math.round(seconds * 1000)} ms`
  if (seconds < 120) return `${Number(seconds.toFixed(3))} s`
  if (seconds < 7200) return `${Number((seconds / 60).toFixed(1))} min`
  return `${Number((seconds / 3600).toFixed(1))} h`
}

/** Width of the UTC interval that contains the true event time. */
export function intervalWidth(earliest: string | null, latest: string | null): number | null {
  if (!earliest || !latest) return null
  return (new Date(latest).getTime() - new Date(earliest).getTime()) / 1000
}

/** Client-side pre-check only; the backend validates every upload again. */
export function validateFile(file: File | null): string | null {
  if (!file) return 'Choose a file to upload.'
  const name = file.name.toLowerCase()
  if (!SUPPORTED_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return `Unsupported file type. Supported: ${SUPPORTED_EXTENSIONS.join(', ')}.`
  }
  if (file.size === 0) return 'The file is empty.'
  if (file.size > MAX_UPLOAD_BYTES) return `The file exceeds the ${formatBytes(MAX_UPLOAD_BYTES)} limit.`
  return null
}
