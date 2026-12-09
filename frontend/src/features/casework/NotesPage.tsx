import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'

import { ErrorNotice } from '../../components/ErrorNotice'
import { StickyNoteIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { addNote, listNotes } from '../../services/casework'
import { NOTE_KINDS, type NoteKind } from '../../types/casework'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'
import { NOTE_META } from './caseworkLabels'

export function NotesPage() {
  const investigation = useCase()
  const queryClient = useQueryClient()
  const notes = useQuery({ queryKey: ['notes', investigation.id], queryFn: ({ signal }) => listNotes(investigation.id, signal) })
  const [kind, setKind] = useState<NoteKind>('observation')
  const [body, setBody] = useState('')
  const add = useMutation({
    mutationFn: () => addNote(investigation.id, { kind, body: body.trim() }),
    onSuccess: async () => {
      setBody('')
      await queryClient.invalidateQueries({ queryKey: ['notes', investigation.id] })
    },
  })
  const canWrite = !investigation.is_archived

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (body.trim()) add.mutate()
  }

  return (
    <div className="space-y-6">
      {canWrite ? (
        <Panel title="Add a note" description="Notes are append-only: correct a note by adding a new one.">
          <form onSubmit={onSubmit} className="space-y-3" aria-label="Add note">
            {add.isError ? <ErrorNotice title="Not saved" message={errorMessage(add.error)} /> : null}
            <div className="space-y-1">
              <label htmlFor="note-kind" className={labelBase}>Kind</label>
              <select id="note-kind" className={inputBase} value={kind} onChange={(e) => setKind(e.target.value as NoteKind)}>
                {NOTE_KINDS.map((k) => <option key={k} value={k}>{NOTE_META[k].label}</option>)}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="note-body" className={labelBase}>Note</label>
              <textarea id="note-body" rows={4} maxLength={20000} className={inputBase} value={body} onChange={(e) => setBody(e.target.value)} />
            </div>
            {kind === 'conclusion' ? (
              <p className="text-xs text-ink-faint">Conclusions are recorded as investigator conclusions, separately from any automated output.</p>
            ) : null}
            <button type="submit" className={buttonPrimary} disabled={!body.trim() || add.isPending}>Add note</button>
          </form>
        </Panel>
      ) : null}

      <Panel title="Investigator notes" description="Newest first.">
        {notes.isError ? (
          <ErrorNotice title="Could not load notes" message={errorMessage(notes.error)} />
        ) : notes.isPending ? (
          <p className="text-sm text-ink-muted">Loading…</p>
        ) : notes.data.length === 0 ? (
          <div className="py-8 text-center">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><StickyNoteIcon size={28} className="text-ink-faint" /></div>
            <p className="mt-4 text-sm text-ink-muted">No notes yet</p>
            <p className="mt-1 text-xs text-ink-faint">Add observations, conclusions, or comments about this case.</p>
          </div>
        ) : (
          <ul className="space-y-3">
            {notes.data.map((n) => (
              <li key={n.id} className={`rounded-xl border px-4 py-3 ${n.kind === 'conclusion' ? 'border-kind-conclusion/40 bg-kind-conclusion/5' : 'border-line'}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge tone={NOTE_META[n.kind].tone} label={NOTE_META[n.kind].label} />
                  <span className="font-mono text-[11px] text-ink-faint">{formatUtc(n.created_at)} · {n.author.display_name}</span>
                </div>
                <p className="mt-1 whitespace-pre-wrap break-words text-sm text-ink">{n.body}</p>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}
