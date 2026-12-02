import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  ArrowRightIcon,
  FileIcon,
  LayersIcon,
  RouteIcon,
  ShieldIcon,
  SparkIcon,
} from "../components/icons";
import { Logo, PublicHeader } from "../components/Layout";
import { Alert, Button, LinkButton } from "../components/ui";

const FEATURES = [
  {
    icon: SparkIcon,
    title: "Hybrid job matching",
    text: "Hard eligibility rules, a career-stage-aware weighted score and local semantic similarity, combined into one ranked list.",
  },
  {
    icon: LayersIcon,
    title: "Every score explained",
    text: "See each component's weight and contribution, your strengths, the exact skill gaps and what to do next.",
  },
  {
    icon: RouteIcon,
    title: "Career path discovery",
    text: "Find the careers your skills already overlap with, realistic first steps into them, and a learning plan.",
  },
  {
    icon: FileIcon,
    title: "Resume extraction",
    text: "Upload a PDF or DOCX. Skills, education and experience are suggested, and you approve each change.",
  },
];

const STEPS = [
  ["Build your profile", "Career stage, skills with levels, target roles and preferences, or start from your resume."],
  ["Get ranked matches", "Each listing is checked for eligibility, scored for compatibility and potential."],
  ["Plan your path", "Compare career fits, close the skill gaps that matter, and track listings you like."],
];

export function LandingPage() {
  const { user, startGuest } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    document.title = "CareerMatch · explainable job and career matching";
  }, []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function tryDemo() {
    if (user) {
      navigate("/app");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await startGuest();
      navigate("/app");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen">
      <PublicHeader />

      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgb(255_255_255/0.03)_1px,transparent_1px),linear-gradient(to_bottom,rgb(255_255_255/0.03)_1px,transparent_1px)] bg-[size:48px_48px] [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_75%)]" />
        <div className="relative mx-auto max-w-6xl px-4 pt-20 pb-16 sm:px-6 sm:pt-28">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-electric-500/30 bg-electric-500/10 px-3 py-1 text-xs font-medium text-electric-300">
              <ShieldIcon className="h-3.5 w-3.5" /> Runs fully offline · no paid AI services
            </span>
            <h1 className="mt-6 text-4xl font-semibold tracking-tight text-white sm:text-6xl">
              Job and career matching <span className="gradient-text">you can actually explain</span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base text-slate-400 sm:text-lg">
              CareerMatch compares your skills, experience and goals with job listings and career paths, then shows
              exactly why each one fits, what's missing, and how to close the gap. Built for students, fresh
              graduates, career shifters and experienced professionals.
            </p>
            <div className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Button size="lg" onClick={tryDemo} loading={busy}>
                {user ? "Open your dashboard" : "Try the demo, no sign-up"} <ArrowRightIcon className="h-4 w-4" />
              </Button>
              {!user && (
                <LinkButton to="/register" variant="secondary" size="lg">
                  Create a free account
                </LinkButton>
              )}
            </div>
            {error && (
              <Alert tone="red" className="mx-auto mt-6 max-w-md text-left">
                {error}
              </Alert>
            )}
            <p className="mt-4 text-xs text-slate-500">
              Demo sessions are temporary and deleted after 24 hours.
            </p>
          </div>

          <div className="mx-auto mt-16 max-w-4xl">
            <ExplainedScorePreview />
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="card p-5">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-electric-500/20 to-violet-500/20 text-electric-300 ring-1 ring-white/10">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="mt-4 font-semibold text-white">{title}</h3>
              <p className="mt-2 text-sm text-slate-400">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <h2 className="text-center text-2xl font-semibold text-white sm:text-3xl">How it works</h2>
        <ol className="mt-10 grid gap-4 md:grid-cols-3">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="card p-6">
              <span className="font-mono text-sm text-violet-300">0{i + 1}</span>
              <h3 className="mt-2 text-lg font-semibold text-white">{title}</h3>
              <p className="mt-2 text-sm text-slate-400">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
        <div className="card grid gap-6 p-6 sm:p-8 md:grid-cols-3">
          <div>
            <h3 className="font-semibold text-white">Honest by design</h3>
            <p className="mt-2 text-sm text-slate-400">
              Scores describe how well a profile matches what a listing or career asks for. They are never a
              prediction or probability of being hired.
            </p>
          </div>
          <div>
            <h3 className="font-semibold text-white">Sample data, clearly labelled</h3>
            <p className="mt-2 text-sm text-slate-400">
              The demo catalogue contains synthetic listings from fictional companies. They are not real
              openings and can't be applied to.
            </p>
          </div>
          <div>
            <h3 className="font-semibold text-white">Your data stays yours</h3>
            <p className="mt-2 text-sm text-slate-400">
              Strict per-user isolation, private resume storage, and one-click account deletion that removes
              everything, including files.
            </p>
          </div>
        </div>
      </section>

      <footer className="border-t border-white/[0.06] py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 text-xs text-slate-500 sm:flex-row sm:px-6">
          <Logo />
          <p>FastAPI · PostgreSQL + pgvector · React · a portfolio project</p>
          <Link to="/login" className="hover:text-slate-300">
            Sign in
          </Link>
        </div>
      </footer>
    </div>
  );
}

/** A static illustration of the score breakdown layout (labelled as an example). */
function ExplainedScorePreview() {
  const rows = [
    ["Skill coverage", 0.75, "+17.2"],
    ["Role relevance", 1, "+12.5"],
    ["Semantic similarity", 0.86, "+12.0"],
    ["Experience", 0.67, "+5.4"],
  ] as const;
  return (
    <div className="card relative overflow-hidden p-5 sm:p-6" aria-label="Example of an explained score">
      <div className="absolute -top-24 -right-24 h-64 w-64 rounded-full bg-violet-500/20 blur-3xl" />
      <div className="relative flex flex-col gap-6 md:flex-row md:items-center">
        <div className="md:w-1/3">
          <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">Example breakdown</p>
          <p className="mt-1 text-lg font-semibold text-white">Junior Backend Engineer</p>
          <p className="mt-3 text-5xl font-semibold text-white">
            78<span className="text-xl text-slate-500">/100</span>
          </p>
          <p className="mt-1 text-sm text-emerald-300">Eligible · good match</p>
        </div>
        <div className="flex-1 space-y-3">
          {rows.map(([label, value, points]) => (
            <div key={label}>
              <div className="flex justify-between text-xs">
                <span className="text-slate-300">{label}</span>
                <span className="font-mono text-slate-400">{points}</span>
              </div>
              <div className="mt-1.5 h-1.5 rounded-full bg-white/[0.07]">
                <div className="h-full rounded-full bg-gradient-to-r from-electric-500 to-violet-glow" style={{ width: `${value * 100}%` }} />
              </div>
            </div>
          ))}
          <p className="pt-1 text-xs text-slate-500">Missing: PostgreSQL · Next step: learn it to reach 89/100 potential</p>
        </div>
      </div>
    </div>
  );
}
