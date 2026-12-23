import { useEffect, useId, useRef, useState } from "react";

interface InfoPopoverProps {
  title: string;
  body: string;
  align?: "left" | "right" | "center";
  label?: string;
}

export function InfoPopover({
  title,
  body,
  align = "left",
  label,
}: InfoPopoverProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const popoverId = useId();

  useEffect(() => {
    if (!open) return;
    function onDocClick(event: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <span className="dg-info-wrap" ref={rootRef}>
      <button
        type="button"
        className={`dg-info-btn ${open ? "open" : ""}`}
        aria-label={label ?? `Explain ${title}`}
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
      >
        ?
      </button>
      {open && (
        <span
          id={popoverId}
          role="dialog"
          aria-label={title}
          className={`dg-info-popover dg-info-${align}`}
          onClick={(e) => e.stopPropagation()}
        >
          <span className="dg-info-title">{title}</span>
          <span className="dg-info-body">{body}</span>
        </span>
      )}
    </span>
  );
}
