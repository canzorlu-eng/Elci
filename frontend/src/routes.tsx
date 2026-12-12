import { Navigate, type RouteObject } from 'react-router'

import { DashboardPage } from './features/dashboard/DashboardPage'
import { SahnePage } from './features/sahne/SahnePage'
import { StaffPage } from './features/staff/StaffPage'

// The stage (/sahne) is the citizen screen; staff (/staff) and the dashboard (/dashboard)
// open on their own screens.
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/sahne" replace /> },
  { path: '/staff', element: <StaffPage /> },
  { path: '/dashboard', element: <DashboardPage /> },
  { path: '/sahne', element: <SahnePage /> },
  { path: '*', element: <Navigate to="/sahne" replace /> },
]
