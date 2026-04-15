import React from "react";
import { ChevronLeft } from "lucide-react";
import { useBackNavigation } from "../hooks/useBackNavigation";

/**
 * Reusable back button that navigates to the previous history entry.
 * Falls back to `fallback` when no history exists (e.g. direct page load).
 *
 * @param {string}  fallback   Fallback route when no history is present. Default: "/dashboard"
 * @param {string}  label      Button label text. Default: "Back"
 * @param {string}  className  Optional Tailwind override for the button element.
 */
export default function BackButton({
  fallback = "/dashboard",
  label = "Back",
  className,
}) {
  const goBack = useBackNavigation(fallback);

  return (
    <button
      onClick={goBack}
      className={
        className ||
        "flex items-center gap-1.5 text-xs text-zinc-500 hover:text-zinc-300 transition-colors duration-150 px-2 py-1.5 rounded-md hover:bg-white/5 w-full"
      }
    >
      <ChevronLeft size={13} strokeWidth={2} />
      {label}
    </button>
  );
}
