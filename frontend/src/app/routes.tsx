import type { RouteObject } from 'react-router'

import { AppShell } from '../components/layout/AppShell'
import { LoginPage } from '../features/auth/LoginPage'
import { RequireAuth } from '../features/auth/RequireAuth'
import { HypothesesPage } from '../features/casework/HypothesesPage'
import { HypothesisDetailPage } from '../features/casework/HypothesisDetailPage'
import { NotesPage } from '../features/casework/NotesPage'
import { ReportsPage } from '../features/casework/ReportsPage'
import { DashboardPage } from '../features/dashboard/DashboardPage'
import { EventDetailPage } from '../features/evidence/EventDetailPage'
import { EventsPage } from '../features/evidence/EventsPage'
import { EvidenceDetailPage } from '../features/evidence/EvidenceDetailPage'
import { EvidenceListPage } from '../features/evidence/EvidenceListPage'
import { FindingDetailPage } from '../features/findings/FindingDetailPage'
import { FindingsPage } from '../features/findings/FindingsPage'
import { CaseLayout } from '../features/investigations/CaseLayout'
import { EditInvestigationPage } from '../features/investigations/EditInvestigationPage'
import { InvestigationDetailPage } from '../features/investigations/InvestigationDetailPage'
import { InvestigationsPage } from '../features/investigations/InvestigationsPage'
import { NewInvestigationPage } from '../features/investigations/NewInvestigationPage'
import { SystemStatusPage } from '../features/system/SystemStatusPage'
import { NotFoundPage } from './NotFoundPage'

export const routes: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  {
    path: '/',
    element: <AppShell />,
    children: [
      { path: 'system', element: <SystemStatusPage /> },
      {
        element: <RequireAuth />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: 'investigations', element: <InvestigationsPage /> },
          { path: 'investigations/new', element: <NewInvestigationPage /> },
          {
            path: 'investigations/:investigationId',
            element: <CaseLayout />,
            children: [
              { index: true, element: <InvestigationDetailPage /> },
              { path: 'evidence', element: <EvidenceListPage /> },
              { path: 'evidence/:evidenceId', element: <EvidenceDetailPage /> },
              { path: 'events', element: <EventsPage /> },
              { path: 'events/:eventId', element: <EventDetailPage /> },
              { path: 'findings', element: <FindingsPage /> },
              { path: 'findings/:findingId', element: <FindingDetailPage /> },
              { path: 'hypotheses', element: <HypothesesPage /> },
              { path: 'hypotheses/:hypothesisId', element: <HypothesisDetailPage /> },
              { path: 'notes', element: <NotesPage /> },
              { path: 'reports', element: <ReportsPage /> },
            ],
          },
          { path: 'investigations/:investigationId/edit', element: <EditInvestigationPage /> },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
