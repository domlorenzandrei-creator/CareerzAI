import { useEffect, useId, useState } from "react";
import { skillsApi } from "../api/endpoints";
import type { Skill } from "../api/types";
import { cx } from "./ui";

/** Autocomplete over the shared skill vocabulary (GET /skills searches names, slugs and aliases). */
export function SkillPicker({
  onPick,
  exclude = [],
  placeholder = "Search skills, e.g. postgres, react, excel",
}: {
  onPick: (skill: Skill) => void;
  exclude?: string[];
  placeholder?: string;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Skill[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const excludeKey = exclude.join("|");

  useEffect(() => {
    const q = query.trim();
    if (!q) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      skillsApi
        .search(q)
        .then((skills) => {
          if (cancelled) return;
          setResults(skills.filter((s) => !excludeKey.split("|").includes(s.slug)));
          setActive(0);
          setOpen(true);
        })
        .catch(() => !cancelled && setResults([]));
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, excludeKey]);

  function pick(skill: Skill) {
    onPick(skill);
    setQuery("");
    setResults([]);
    setOpen(false);
  }

  const visible = query.trim() ? results : [];

  return (
    <div className="relative">
      <input
        className="input"
        role="combobox"
        aria-expanded={open && visible.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-label="Search skills"
        placeholder={placeholder}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (!visible.length) return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => (a + 1) % visible.length);
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => (a - 1 + visible.length) % visible.length);
          } else if (e.key === "Enter") {
            e.preventDefault();
            const skill = visible[active];
            if (skill) pick(skill);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && visible.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-white/10 bg-ink-800 p-1 shadow-xl"
        >
          {visible.map((skill, i) => (
            <li
              key={skill.id}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(skill);
              }}
              className={cx(
                "flex cursor-pointer items-center justify-between rounded-md px-3 py-2 text-sm",
                i === active ? "bg-white/[0.07] text-white" : "text-zinc-300 hover:bg-white/5",
              )}
            >
              {skill.name}
              {skill.category && <span className="text-xs text-zinc-500">{skill.category.replace(/_/g, " ")}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Free-text chips (used for target roles). */
export function TagInput({
  value,
  onChange,
  max = 10,
  placeholder,
  id,
}: {
  value: string[];
  onChange: (tags: string[]) => void;
  max?: number;
  placeholder?: string;
  id?: string;
}) {
  const [draft, setDraft] = useState("");
  function add() {
    const tag = draft.trim().replace(/\s+/g, " ");
    if (!tag || tag.length > 100) return;
    if (!value.some((v) => v.toLowerCase() === tag.toLowerCase()) && value.length < max) {
      onChange([...value, tag]);
    }
    setDraft("");
  }
  return (
    <div className="input flex flex-wrap items-center gap-1.5 py-1.5">
      {value.map((tag) => (
        <span key={tag} className="inline-flex items-center gap-1 rounded-md bg-white/[0.07] px-2 py-0.5 text-xs text-zinc-100">
          {tag}
          <button
            type="button"
            className="-mr-1 inline-flex h-6 w-6 items-center justify-center rounded text-zinc-100 hover:text-white"
            aria-label={`Remove ${tag}`}
            onClick={() => onChange(value.filter((v) => v !== tag))}
          >
            ×
          </button>
        </span>
      ))}
      <input
        id={id}
        className="min-w-[8rem] flex-1 bg-transparent py-0.5 text-sm outline-none placeholder:text-zinc-500"
        placeholder={value.length >= max ? `Up to ${max}` : placeholder}
        disabled={value.length >= max}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === ",") {
            e.preventDefault();
            add();
          } else if (e.key === "Backspace" && !draft && value.length) {
            onChange(value.slice(0, -1));
          }
        }}
        onBlur={add}
      />
    </div>
  );
}
