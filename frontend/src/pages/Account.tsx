import { useState } from "react";
import { useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { authApi } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { LogoutIcon, TrashIcon } from "../components/icons";
import { Alert, Badge, Button, Card, ConfirmDialog, LinkButton, PageHeader } from "../components/ui";
import { shortDate } from "../lib/format";

export function AccountPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!user) return null;

  async function deleteAccount() {
    setBusy(true);
    setError(null);
    try {
      await authApi.deleteAccount();
      logout("Your account and all its data were deleted.");
      navigate("/login", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Account" />
      <div className="max-w-2xl space-y-4">
        <Card>
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs text-slate-500 uppercase">Signed in as</p>
              <p className="mt-1 text-lg font-medium text-white">{user.is_guest ? "Guest" : user.email}</p>
              <p className="mt-1 text-sm text-slate-400">
                {user.is_guest
                  ? `Temporary session, deleted ${user.expires_at ? `after ${new Date(user.expires_at).toLocaleString()}` : "within 24 hours"}.`
                  : `Member since ${shortDate(user.created_at)}.`}
              </p>
            </div>
            <Badge tone={user.is_guest ? "violet" : "green"}>{user.is_guest ? "Guest" : "Registered"}</Badge>
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => { logout(); navigate("/"); }}>
              <LogoutIcon className="h-4 w-4" /> Sign out
            </Button>
            {user.is_guest && <LinkButton to="/register">Create a permanent account</LinkButton>}
          </div>
        </Card>

        <Card className="border-rose-500/20">
          <h2 className="font-semibold text-rose-200">Delete {user.is_guest ? "this guest session" : "account"}</h2>
          <p className="mt-2 text-sm text-slate-400">
            Permanently deletes your account, profile, skills, saved jobs, feedback, uploaded resume file and its
            extracted data. This can't be undone.
          </p>
          {error && <Alert tone="red" className="mt-3">{error}</Alert>}
          <Button variant="danger" className="mt-4" onClick={() => setConfirming(true)}>
            <TrashIcon className="h-4 w-4" /> Delete everything
          </Button>
        </Card>
      </div>
      <ConfirmDialog
        open={confirming}
        title="Delete your account and all data?"
        confirmLabel="Yes, delete everything"
        danger
        busy={busy}
        onConfirm={deleteAccount}
        onCancel={() => setConfirming(false)}
      >
        Your profile, skills, saved jobs, feedback and resume file are removed immediately. You'll be signed out.
      </ConfirmDialog>
    </>
  );
}
