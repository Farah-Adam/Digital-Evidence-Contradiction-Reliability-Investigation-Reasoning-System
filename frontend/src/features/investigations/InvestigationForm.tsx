import { type FormEvent, type ReactNode, useState } from 'react'

import { ErrorNotice } from '../../components/ErrorNotice'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { ApiError, errorMessage } from '../../services/api'
import {
  INVESTIGATION_PRIORITIES,
  INVESTIGATION_TYPES,
  type InvestigationInput,
  type InvestigationPriority,
  type InvestigationType,
} from '../../types/investigation'
import { PRIORITY_META, TYPE_LABELS } from './labels'
import { DESCRIPTION_MAX, type Errors, TITLE_MAX, validateInvestigation } from './validation'

interface InvestigationFormProps {
  initial: InvestigationInput
  submitLabel: string
  pendingLabel: string
  onSubmit: (values: InvestigationInput) => void
  isPending: boolean
  error: unknown
  /** Extra read-only context shown above the fields (e.g. the owner). */
  context?: ReactNode
  secondaryAction?: ReactNode
}

export function InvestigationForm({
  initial,
  submitLabel,
  pendingLabel,
  onSubmit,
  isPending,
  error,
  context,
  secondaryAction,
}: InvestigationFormProps) {
  const [values, setValues] = useState<InvestigationInput>(initial)
  const [clientErrors, setClientErrors] = useState<Errors>({})

  const serverErrors = error instanceof ApiError ? error.fieldErrors : {}
  const fieldError = (field: keyof InvestigationInput) => clientErrors[field] ?? serverErrors[field]

  function set<K extends keyof InvestigationInput>(field: K, value: InvestigationInput[K]) {
    setValues((current) => ({ ...current, [field]: value }))
    setClientErrors((current) => ({ ...current, [field]: undefined }))
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const errors = validateInvestigation(values)
    setClientErrors(errors)
    if (Object.keys(errors).length === 0) {
      onSubmit({ ...values, title: values.title.trim(), description: values.description.trim() })
    }
  }

  const describedBy = (field: string, hint?: string) =>
    [hint, fieldError(field as keyof InvestigationInput) ? `${field}-error` : undefined]
      .filter(Boolean)
      .join(' ') || undefined

  const errorText = (field: keyof InvestigationInput) =>
    fieldError(field) ? (
      <p id={`${field}-error`} className="text-xs text-critical">
        <span aria-hidden="true">✕ </span>
        {fieldError(field)}
      </p>
    ) : null

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      {error ? <ErrorNotice title="Not saved" message={errorMessage(error)} /> : null}
      {context}

      <div className="space-y-1">
        <label htmlFor="title" className={labelBase}>
          Title <span className="text-critical">*</span>
        </label>
        <input
          id="title"
          value={values.title}
          maxLength={TITLE_MAX}
          required
          aria-invalid={Boolean(fieldError('title'))}
          aria-describedby={describedBy('title')}
          onChange={(e) => set('title', e.target.value)}
          className={inputBase}
        />
        {errorText('title')}
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="investigation_type" className={labelBase}>
            Investigation type <span className="text-critical">*</span>
          </label>
          <select
            id="investigation_type"
            value={values.investigation_type}
            aria-invalid={Boolean(fieldError('investigation_type'))}
            aria-describedby={describedBy('investigation_type')}
            onChange={(e) => set('investigation_type', e.target.value as InvestigationType)}
            className={inputBase}
          >
            {INVESTIGATION_TYPES.map((type) => (
              <option key={type} value={type}>
                {TYPE_LABELS[type]}
              </option>
            ))}
          </select>
          {errorText('investigation_type')}
        </div>

        <fieldset className="space-y-1">
          <legend className={labelBase}>Priority</legend>
          <div className="flex flex-wrap gap-2 pt-0.5">
            {INVESTIGATION_PRIORITIES.map((priority) => (
              <label
                key={priority}
                className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm ${
                  values.priority === priority
                    ? 'border-primary bg-primary/10 text-ink shadow-sm'
                    : 'border-line-strong text-ink-muted hover:bg-surface-2 hover:border-ink-faint/30'
                }`}
              >
                <input
                  type="radio"
                  name="priority"
                  value={priority}
                  checked={values.priority === priority}
                  onChange={() => set('priority', priority as InvestigationPriority)}
                  className="accent-primary"
                />
                {PRIORITY_META[priority].label}
              </label>
            ))}
          </div>
          {errorText('priority')}
        </fieldset>
      </div>

      <div className="space-y-1">
        <label htmlFor="description" className={labelBase}>
          Description / case context
        </label>
        <textarea
          id="description"
          rows={7}
          value={values.description}
          maxLength={DESCRIPTION_MAX}
          aria-invalid={Boolean(fieldError('description'))}
          aria-describedby={describedBy('description', 'description-hint')}
          onChange={(e) => set('description', e.target.value)}
          className={`${inputBase} font-sans leading-relaxed`}
        />
        <p id="description-hint" className="text-xs text-ink-faint">
          Background, scope and investigation questions. Facts only; no conclusions.{' '}
          {values.description.length.toLocaleString('en')} / {DESCRIPTION_MAX.toLocaleString('en')}
        </p>
        {errorText('description')}
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
        <button type="submit" className={buttonPrimary} disabled={isPending}>
          {isPending ? pendingLabel : submitLabel}
        </button>
        {secondaryAction}
      </div>
    </form>
  )
}
