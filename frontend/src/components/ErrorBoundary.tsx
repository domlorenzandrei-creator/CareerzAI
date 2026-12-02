import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";
import { AlertIcon } from "./icons";

interface State {
  failed: boolean;
}

/**
 * Catches rendering errors so one broken page shows a recovery message instead of a blank
 * screen. Error details stay in the browser console; users see a plain message.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Page failed to render", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="card mx-auto mt-10 flex max-w-md flex-col items-center gap-3 p-8 text-center">
        <AlertIcon className="h-8 w-8 text-rose-300" />
        <h1 className="text-lg font-semibold text-white">This page ran into a problem</h1>
        <p className="text-sm text-slate-400">
          Your data is safe. Reload the page, or go back to the dashboard and try again.
        </p>
        <div className="mt-2 flex gap-2">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-lg bg-gradient-to-r from-electric-500 to-violet-glow px-4 py-2 text-sm font-medium text-white"
          >
            Reload
          </button>
          <a href="/app" className="rounded-lg border border-white/10 px-4 py-2 text-sm text-slate-200 hover:bg-white/5">
            Dashboard
          </a>
        </div>
      </div>
    );
  }
}
