import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no layout engine; the app only scrolls for convenience.
window.scrollTo = () => {};

afterEach(() => {
  cleanup();
  localStorage.clear();
});
