import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { AppLayout } from "./components/Layout";
import { Loading } from "./components/ui";
import { LoginPage, RegisterPage } from "./pages/Auth";
import { LandingPage } from "./pages/Landing";
import { NotFoundPage } from "./pages/NotFound";

// The public pages ship in the main bundle; each signed-in screen is its own chunk, loaded on
// first visit, so the landing page doesn't download the whole app.
const page = <K extends string>(load: () => Promise<Record<K, React.ComponentType>>, name: K) =>
  lazy(() => load().then((m) => ({ default: m[name] })));

const DashboardPage = page(() => import("./pages/Dashboard"), "DashboardPage");
const ProfilePage = page(() => import("./pages/Profile"), "ProfilePage");
const RecommendationsPage = page(() => import("./pages/Recommendations"), "RecommendationsPage");
const RecommendationDetailPage = page(
  () => import("./pages/RecommendationDetail"),
  "RecommendationDetailPage",
);
const CareersPage = page(() => import("./pages/Careers"), "CareersPage");
const CareerDetailPage = page(() => import("./pages/CareerDetail"), "CareerDetailPage");
const JobsPage = page(() => import("./pages/Jobs"), "JobsPage");
const JobDetailPage = page(() => import("./pages/JobDetail"), "JobDetailPage");
const SavedJobsPage = page(() => import("./pages/SavedJobs"), "SavedJobsPage");
const ResumePage = page(() => import("./pages/Resume"), "ResumePage");
const AccountPage = page(() => import("./pages/Account"), "AccountPage");

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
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
    </Suspense>
  );
}
