// Class strings shared by components (kept apart from them so Fast Refresh works).
// Colors are the theme tokens in index.css.

/** Button styles, for <button> and for links that act as buttons. */
export const buttonClass = {
  primary:
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-control bg-accent px-5 font-medium text-white transition-[color,background-color,transform] duration-150 ease-out active:scale-[0.98] hover:bg-accent-hover disabled:opacity-50",
  secondary:
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-control border border-line-strong bg-surface px-5 font-medium text-ink transition-colors duration-150 ease-out hover:bg-sunken disabled:opacity-50",
  danger:
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-control border border-line-strong bg-surface px-5 font-medium text-danger transition-colors duration-150 ease-out hover:bg-danger-bg disabled:opacity-50",
  dangerStrong:
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-control border-[1.5px] border-danger bg-surface px-5 font-medium text-danger transition-colors duration-150 ease-out hover:bg-danger-bg disabled:opacity-50",
  link: "font-medium text-accent underline-offset-4 hover:text-accent-hover hover:underline",
} as const;
