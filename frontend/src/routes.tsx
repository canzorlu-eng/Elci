import { Navigate, type RouteObject } from 'react-router'

import { DashboardPage } from './features/dashboard/DashboardPage'
import { KioskPage } from './features/kiosk/KioskPage'
import { SahnePage } from './features/sahne/SahnePage'
import { StaffPage } from './features/staff/StaffPage'

// Three surfaces on one device: citizen kiosk, staff desk, institutional dashboard,
// plus the stage mode that shows kiosk and desk side by side for live demos.
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/kiosk" replace /> },
  { path: '/kiosk', element: <KioskPage /> },
  { path: '/staff', element: <StaffPage /> },
  { path: '/dashboard', element: <DashboardPage /> },
  { path: '/sahne', element: <SahnePage /> },
  { path: '*', element: <Navigate to="/kiosk" replace /> },
]
