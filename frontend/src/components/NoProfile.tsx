import { ApiError } from "../api/client";
import { UserIcon } from "./icons";
import { EmptyState, LinkButton } from "./ui";

export function isProfileMissing(error: unknown): boolean {
  return error instanceof ApiError && error.code === "profile_not_found";
}

export function NoProfile({ what }: { what: string }) {
  return (
    <EmptyState
      icon={<UserIcon />}
      title="Create your profile first"
      action={
        <div className="flex flex-wrap justify-center gap-2">
          <LinkButton to="/app/profile">Create profile</LinkButton>
          <LinkButton to="/app/resume" variant="secondary">Start from a resume</LinkButton>
        </div>
      }
    >
      {what} are computed from your own profile: your career stage, skills, target roles and preferences.
    </EmptyState>
  );
}
