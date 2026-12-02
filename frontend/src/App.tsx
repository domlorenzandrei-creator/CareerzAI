import { Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { AppLayout } from "./components/Layout";
import { AccountPage } from "./pages/Account";
import { CareerDetailPage } from "./pages/CareerDetail";
import { CareersPage } from "./pages/Careers";
import { DashboardPage } from "./pages/Dashboard";
import { JobDetailPage } from "./pages/JobDetail";
import { JobsPage } from "./pages/Jobs";
import { LandingPage } from "./pages/Landing";
import { LoginPage, RegisterPage } from "./pages/Auth";
import { NotFoundPage } from "./pages/NotFound";
import { ProfilePage } from "./pages/Profile";
import { RecommendationDetailPage } from "./pages/RecommendationDetail";
import { RecommendationsPage } from "./pages/Recommendations";
import { ResumePage } from "./pages/Resume";
import { SavedJobsPage } from "./pages/SavedJobs";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="profile" element={<ProfilePage />} />
        <Route path="recommendations" element={<RecommendationsPage />} />
        <Route path="recommendations/:jobId" element={<RecommendationDetailPage />} />
        <Route path="careers" element={<CareersPage />} />
        <Route path="careers/:slug" element={<CareerDetailPage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="jobs/:jobId" element={<JobDetailPage />} />
        <Route path="saved" element={<SavedJobsPage />} />
        <Route path="resume" element={<ResumePage />} />
        <Route path="account" element={<AccountPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
