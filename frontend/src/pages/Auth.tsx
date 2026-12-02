import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { ApiError, errorMessage } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Logo } from "../components/Layout";
import { Alert, Button, Field, useDocumentTitle } from "../components/ui";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function AuthShell({ title, subtitle, children }: { title: string; subtitle: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-8 flex justify-center">
          <Logo />
        </Link>
        <div className="card p-6 sm:p-8">
          <h1 className="text-2xl font-semibold text-white">{title}</h1>
          <p className="mt-1.5 text-sm text-slate-400">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

function GuestButton() {
  const { startGuest } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="mt-6 border-t border-white/[0.06] pt-6 text-center">
      <Button
        variant="secondary"
        className="w-full"
        loading={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await startGuest();
            navigate("/app");
          } catch (err) {
            setError(errorMessage(err));
            setBusy(false);
          }
        }}
      >
        Continue as a guest
      </Button>
      <p className="mt-2 text-xs text-slate-500">No sign-up. Guest data is deleted after 24 hours.</p>
      {error && <Alert tone="red" className="mt-3 text-left">{error}</Alert>}
    </div>
  );
}

function useRedirectTarget(): string {
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  return from && from.startsWith("/app") ? from : "/app";
}

export function LoginPage() {
  useDocumentTitle("Sign in");
  const { user, login, notice, clearNotice } = useAuth();
  const navigate = useNavigate();
  const target = useRedirectTarget();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user && !busy) return <Navigate to={target} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!EMAIL_RE.test(email.trim()) || !password) {
      setError("Enter your email address and password.");
      return;
    }
    setBusy(true);
    setError(null);
    clearNotice();
    try {
      await login(email.trim(), password);
      navigate(target, { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "invalid_credentials"
          ? "That email and password don't match an account."
          : errorMessage(err),
      );
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Welcome back"
      subtitle={
        <>
          New here?{" "}
          <Link to="/register" className="font-medium text-electric-300 hover:text-electric-400">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {notice && <Alert tone="amber">{notice}</Alert>}
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Email">
          {(id) => (
            <input id={id} type="email" autoComplete="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
          )}
        </Field>
        <Field label="Password">
          {(id) => (
            <input id={id} type="password" autoComplete="current-password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} />
          )}
        </Field>
        <Button type="submit" className="w-full" loading={busy}>
          Sign in
        </Button>
      </form>
      <GuestButton />
    </AuthShell>
  );
}

export function RegisterPage() {
  useDocumentTitle("Create account");
  const { user, register, convertGuest } = useAuth();
  const navigate = useNavigate();
  const isGuest = !!user?.is_guest;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);

  if (user && !user.is_guest && !busy) return <Navigate to="/app" replace />;

  const errors = {
    email: !EMAIL_RE.test(email.trim()) ? "Enter a valid email address." : undefined,
    password:
      password.length < 8 || password.length > 128
        ? "Use 8–128 characters."
        : !password.trim()
          ? "The password can't be blank."
          : undefined,
    confirm: confirm !== password ? "The passwords don't match." : undefined,
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (errors.email || errors.password || errors.confirm) return;
    setBusy(true);
    setError(null);
    try {
      if (isGuest) {
        // Keep everything the guest already did: same account, now with credentials.
        await convertGuest(email.trim(), password);
        navigate("/app", { replace: true, state: { converted: true } });
      } else {
        await register(email.trim(), password);
        navigate("/app/profile", { replace: true });
      }
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "email_taken"
          ? "An account with this email already exists. Try signing in."
          : errorMessage(err),
      );
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={isGuest ? "Keep your guest data" : "Create your account"}
      subtitle={
        isGuest ? (
          "Add an email and password to turn this guest session into a permanent account."
        ) : (
          <>
            Already registered?{" "}
            <Link to="/login" className="font-medium text-electric-300 hover:text-electric-400">
              Sign in
            </Link>
          </>
        )
      }
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {isGuest && (
          <Alert tone="blue">
            Your profile, skills, resume, saved jobs and feedback stay exactly as they are, and the
            24-hour expiry is removed.
          </Alert>
        )}
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Email" error={touched ? errors.email : undefined}>
          {(id) => (
            <input id={id} type="email" autoComplete="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
          )}
        </Field>
        <Field label="Password" hint="8–128 characters." error={touched ? errors.password : undefined}>
          {(id) => (
            <input id={id} type="password" autoComplete="new-password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} />
          )}
        </Field>
        <Field label="Confirm password" error={touched ? errors.confirm : undefined}>
          {(id) => (
            <input id={id} type="password" autoComplete="new-password" className="input" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          )}
        </Field>
        <Button type="submit" className="w-full" loading={busy}>
          {isGuest ? "Create account and keep my data" : "Create account"}
        </Button>
      </form>
      {!user && <GuestButton />}
    </AuthShell>
  );
}
