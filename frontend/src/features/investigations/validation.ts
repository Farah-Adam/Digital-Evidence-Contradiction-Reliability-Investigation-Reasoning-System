import { INVESTIGATION_TYPES, type InvestigationInput } from '../../types/investigation'

// Mirrors backend/app/schemas/investigation.py. The server re-validates everything.
export const TITLE_MIN = 3
export const TITLE_MAX = 200
export const DESCRIPTION_MAX = 10_000

export type Errors = Partial<Record<keyof InvestigationInput, string>>

export function validateInvestigation(values: InvestigationInput): Errors {
  const errors: Errors = {}
  const title = values.title.trim()
  if (title.length < TITLE_MIN) errors.title = `Title must be at least ${TITLE_MIN} characters.`
  else if (title.length > TITLE_MAX) errors.title = `Title must be at most ${TITLE_MAX} characters.`
  if (values.description.trim().length > DESCRIPTION_MAX) {
    errors.description = `Description must be at most ${DESCRIPTION_MAX.toLocaleString('en')} characters.`
  }
  if (!INVESTIGATION_TYPES.includes(values.investigation_type)) {
    errors.investigation_type = 'Select an investigation type.'
  }
  return errors
}
