import { LinkButton } from "../components/ui";

export function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center">
      <p className="font-mono text-sm text-violet-300">404</p>
      <h1 className="text-2xl font-semibold text-white">This page doesn't exist</h1>
      <p className="text-sm text-slate-400">The link may be broken, or the page may have moved.</p>
      <LinkButton to="/">Back to start</LinkButton>
    </div>
  );
}
