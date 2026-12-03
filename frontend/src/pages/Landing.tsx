import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ArrowRightIcon, FileIcon, GitMergeIcon, LayersIcon, RouteIcon } from "../components/icons";
import { Logo, PublicHeader } from "../components/Layout";
import { Alert, Button, LinkButton, scoreTone } from "../components/ui";

const FEATURES = [
  {
    icon: GitMergeIcon,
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

const PRINCIPLES = [
  [
    "Honest by design",
    "Scores describe how well a profile matches what a listing or career asks for. They are never a prediction or probability of being hired.",
  ],
  [
    "Sample data, clearly labelled",
    "The demo catalogue contains synthetic listings from fictional companies. They are not real openings and can't be applied to.",
  ],
  [
    "Your data stays yours",
    "Strict per-user isolation, private resume storage, and one-click account deletion that removes everything, including files.",
  ],
];

export function LandingPage() {
  const { user, startGuest } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    document.title = "CareerzAI · explainable job and career matching";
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
    <div className="min-h-screen bg-ink-900">
      <PublicHeader />

      <main>
        <section className="mx-auto max-w-6xl px-4 pt-20 pb-20 sm:px-6 sm:pt-28">
          <div className="mx-auto max-w-3xl text-center">
            <h1 className="text-4xl font-semibold tracking-[-0.035em] text-zinc-50 sm:text-6xl sm:leading-[1.05]">
              Job and career matching <span className="text-zinc-400">you can actually explain</span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-400 sm:text-lg">
              CareerzAI compares your skills, experience and goals with job listings and career paths, then shows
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
            <p className="mt-8 font-mono text-xs tracking-wider text-zinc-400 uppercase">
              Runs fully offline · no paid AI services
            </p>
            <p className="mt-2 text-xs text-zinc-500">Demo sessions are temporary and deleted after 24 hours.</p>
          </div>

          <div className="mx-auto mt-16 max-w-4xl">
            <ExplainedScorePreview />
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6" aria-label="Features">
          <div className="grid gap-x-16 gap-y-12 sm:grid-cols-2">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="border-t border-zinc-800 pt-6">
                <Icon className="h-5 w-5 text-zinc-300" />
                <h2 className="mt-4 text-base font-medium text-zinc-50">{title}</h2>
                <p className="mt-2 max-w-[46ch] text-sm leading-relaxed text-zinc-400">{text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 pt-12 pb-20 sm:px-6">
          <h2 className="text-2xl font-semibold tracking-tight text-zinc-50 sm:text-3xl">How it works</h2>
          <ol className="mt-10 grid divide-y divide-zinc-800 border-y border-zinc-800 md:grid-cols-3 md:divide-x md:divide-y-0">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="py-8 md:px-8 md:first:pl-0 md:last:pr-0">
                <span className="font-mono text-xs text-zinc-500 tabular-nums">0{i + 1}</span>
                <h3 className="mt-3 text-lg font-medium text-zinc-50">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="mx-auto max-w-6xl px-4 pt-4 pb-24 sm:px-6" aria-label="Principles">
          <div className="grid gap-x-12 gap-y-10 md:grid-cols-3">
            {PRINCIPLES.map(([title, text]) => (
              <div key={title} className="border-t border-zinc-800 pt-6">
                <h2 className="text-base font-medium text-zinc-50">{title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{text}</p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-zinc-800 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 text-xs text-zinc-500 sm:flex-row sm:px-6">
          <Logo />
          <p>FastAPI · PostgreSQL + pgvector · React · a portfolio project</p>
          <Link to="/login" className="hover:text-zinc-200">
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
    <figure className="rounded-lg border border-zinc-800 bg-ink-800" aria-label="Example of an explained score">
      <figcaption className="flex items-center justify-between gap-4 border-b border-zinc-800 px-5 py-3 sm:px-6">
        <span className="text-sm font-medium text-zinc-100">Junior Backend Engineer</span>
        <span className="font-mono text-[11px] tracking-wider text-zinc-500 uppercase">Example breakdown</span>
      </figcaption>
      <div className="grid gap-8 p-5 sm:p-6 md:grid-cols-[12rem_1fr] md:items-center">
        <div>
          <p className="font-semibold tracking-tight text-zinc-50 tabular-nums">
            <span className="text-6xl">78</span>
            <span className="ml-1 text-xl text-zinc-500">/100</span>
          </p>
          <p className="mt-2 text-sm text-emerald-400">Eligible · good match</p>
        </div>
        <div className="space-y-4">
          {rows.map(([label, value, points]) => (
            <div key={label}>
              <div className="flex items-baseline justify-between text-sm">
                <span className="text-zinc-300">{label}</span>
                <span className="font-mono text-zinc-200 tabular-nums">{points}</span>
              </div>
              <div className="mt-2 h-1.5 rounded-full bg-zinc-800">
                <div className="h-full rounded-full" style={{ width: `${value * 100}%`, background: scoreTone(value * 100) }} />
              </div>
            </div>
          ))}
          <p className="pt-1 text-xs text-zinc-500">Missing: PostgreSQL · Next step: learn it to reach 89/100 potential</p>
        </div>
      </div>
    </figure>
  );
}
