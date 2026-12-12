import { Navigate, type RouteObject } from 'react-router'

import { DashboardPage } from './features/dashboard/DashboardPage'
import { KioskPage } from './features/kiosk/KioskPage'
import { StaffPage } from './features/staff/StaffPage'

// Three surfaces on one device: citizen kiosk, staff desk, institutional dashboard.
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/kiosk" replace /> },
  { path: '/kiosk', element: <KioskPage /> },
  { path: '/staff', element: <StaffPage /> },
  { path: '/dashboard', element: <DashboardPage /> },
  { path: '*', element: <Navigate to="/kiosk" replace /> },
]
