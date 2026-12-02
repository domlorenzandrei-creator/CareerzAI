import { Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useAuth } from "../auth/AuthContext";
import {
  BookmarkIcon,
  BriefcaseIcon,
  FileIcon,
  HomeIcon,
  LogoutIcon,
  MenuIcon,
  RouteIcon,
  SettingsIcon,
  SparkIcon,
  UserIcon,
  XIcon,
} from "./icons";
import { ErrorBoundary } from "./ErrorBoundary";
import { cx, LinkButton, Loading } from "./ui";

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5 font-semibold tracking-tight text-white">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-electric-500 to-violet-glow shadow-lg shadow-violet-500/25">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="white" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M5 12.5l4.5 4.5L19 7.5" />
        </svg>
      </span>
      {!compact && <span className="text-lg">CareerMatch</span>}
    </span>
  );
}

const NAV: { to: string; label: string; icon: (p: { className?: string }) => ReactNode; end?: boolean }[] = [
  { to: "/app", label: "Dashboard", icon: HomeIcon, end: true },
  { to: "/app/recommendations", label: "Job matches", icon: SparkIcon },
  { to: "/app/careers", label: "Career paths", icon: RouteIcon },
  { to: "/app/jobs", label: "Browse jobs", icon: BriefcaseIcon },
  { to: "/app/saved", label: "Saved jobs", icon: BookmarkIcon },
  { to: "/app/profile", label: "Profile", icon: UserIcon },
  { to: "/app/resume", label: "Resume", icon: FileIcon },
  { to: "/app/account", label: "Account", icon: SettingsIcon },
];

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-1" aria-label="Main">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) =>
            cx(
              "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
              isActive
                ? "bg-gradient-to-r from-electric-500/15 to-violet-500/10 text-white ring-1 ring-electric-500/25"
                : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
            )
          }
        >
          <Icon className="h-[18px] w-[18px]" />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

function UserBox() {
  const { user, logout } = useAuth();
  if (!user) return null;
  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
      <p className="truncate text-sm font-medium text-slate-100">{user.is_guest ? "Guest session" : user.email}</p>
      <p className="text-xs text-slate-500">{user.is_guest ? "Temporary demo account" : "Registered account"}</p>
      <button
        type="button"
        onClick={() => logout()}
        className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 transition hover:text-white"
      >
        <LogoutIcon className="h-3.5 w-3.5" /> Sign out
      </button>
    </div>
  );
}

function GuestBanner() {
  const { user } = useAuth();
  if (!user?.is_guest) return null;
  const expires = user.expires_at ? new Date(user.expires_at) : null;
  return (
    <div className="border-b border-violet-400/20 bg-gradient-to-r from-violet-500/10 to-electric-500/10 px-4 py-2 text-center text-xs text-violet-200 sm:text-sm">
      You're exploring as a guest. This session and its data are deleted
      {expires ? ` after ${expires.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}` : " within 24 hours"}.{" "}
      <Link to="/register" className="font-medium text-white underline underline-offset-2">
        Create an account
      </Link>{" "}
      to keep everything you've added.
    </div>
  );
}

/** Lets keyboard users jump past the navigation (first focusable element on every page). */
export function SkipLink() {
  return (
    <a
      href="#main"
      className="sr-only rounded-lg bg-electric-600 px-4 py-2 text-sm font-medium text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50"
    >
      Skip to content
    </a>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const main = useRef<HTMLElement>(null);
  const firstRender = useRef(true);

  // After client-side navigation, move focus to the new page so screen readers announce it
  // (a full page load would do this by itself).
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    main.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="min-h-screen lg:pl-64">
      <SkipLink />
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/[0.06] bg-ink-950/80 p-4 backdrop-blur-xl lg:flex">
        <Link to="/app" className="mb-8 px-2 pt-1">
          <Logo />
        </Link>
        <NavItems />
        <div className="mt-auto">
          <UserBox />
        </div>
      </aside>

      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.06] bg-ink-950/85 px-4 py-3 backdrop-blur-xl lg:hidden">
        <Link to="/app">
          <Logo />
        </Link>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="rounded-lg p-2 text-slate-300 hover:bg-white/5"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
        >
          {open ? <XIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
        </button>
      </header>
      {open && (
        <div className="fixed inset-x-0 top-[57px] bottom-0 z-20 overflow-y-auto bg-ink-950/95 p-4 backdrop-blur-xl lg:hidden">
          <NavItems onNavigate={() => setOpen(false)} />
          <div className="mt-6">
            <UserBox />
          </div>
        </div>
      )}

      <GuestBanner />
      <main
        id="main"
        ref={main}
        tabIndex={-1}
        key={location.pathname}
        className="mx-auto w-full max-w-6xl px-4 py-6 outline-none sm:px-6 sm:py-8 lg:px-8"
      >
        {/* Keyed by path: an error on one page doesn't follow you to the next. */}
        <ErrorBoundary key={location.pathname}>
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  );
}

export function PublicHeader() {
  const { user } = useAuth();
  return (
    <header className="sticky top-0 z-30 border-b border-white/[0.06] bg-ink-900/70 backdrop-blur-xl">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
        <Link to="/">
          <Logo />
        </Link>
        <div className="flex items-center gap-2">
          {user ? (
            <LinkButton to="/app" size="sm">
              Open dashboard
            </LinkButton>
          ) : (
            <>
              <LinkButton to="/login" variant="ghost" size="sm">
                Sign in
              </LinkButton>
              <LinkButton to="/register" size="sm">
                Create account
              </LinkButton>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
