import { createBrowserRouter } from "react-router-dom";
import { AuthPage } from "../features/auth/components/AuthPage";
import { RequireAuth } from "../features/auth/components/RequireAuth";
import { OnboardingPage } from "../features/onboarding/components/OnboardingPage";
import { AppLayout } from "../components/layout/AppLayout";
import { DashboardPage } from "../features/dashboard/components/DashboardPage";
import { DocumentsPage } from "../features/documents/pages/DocumentsPage";
import { CreateTenderPage } from "../features/tenders/pages/CreateTenderPage";
import { TenderDetailsPage } from "../features/tenders/pages/TenderDetailsPage";
import { TendersPage } from "../features/tenders/pages/TendersPage";
import { FeaturePage } from "../components/shared/FeaturePage";

export const router = createBrowserRouter([
  { path: "/login", element: <AuthPage mode="login" /> },
  { path: "/register", element: <AuthPage mode="register" /> },
  {
    path: "/",
    element: <RequireAuth />,
    children: [
      { path: "onboarding", element: <OnboardingPage /> },
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "tenders", element: <TendersPage /> },
          { path: "tenders/new", element: <CreateTenderPage /> },
          { path: "tenders/:tenderId", element: <TenderDetailsPage /> },
          { path: "documents", element: <DocumentsPage /> },
          { path: "reports", element: <FeaturePage title="Reports" /> },
          { path: "settings", element: <FeaturePage title="Settings" /> },
          { path: "*", element: <FeaturePage title="Page not found" /> },
        ],
      },
    ],
  },
]);
