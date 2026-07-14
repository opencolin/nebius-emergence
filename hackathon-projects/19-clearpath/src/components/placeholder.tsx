/** Consistent empty state for routes scaffolded now, filled in later prompts.
    The page title is rendered by the app shell top bar, not here. */
export default function Placeholder({
  title,
  blurb,
}: {
  title: string;
  blurb: string;
}) {
  return (
    <div className="h-full flex flex-col">
      <div className="flex-1 flex items-center justify-center p-8">
        <div
          className="max-w-md text-center rounded-lg px-8 py-10"
          style={{ background: "var(--panel-2)", border: "1px dashed var(--line-2)" }}
        >
          <div
            className="text-[11px] uppercase tracking-[0.25em] mb-3"
            style={{ color: "var(--accent)" }}
          >
            coming soon
          </div>
          <div className="text-lg font-medium mb-2" style={{ color: "var(--text)" }}>
            {title}
          </div>
          <p className="text-[13px] leading-relaxed" style={{ color: "var(--muted)" }}>
            {blurb}
          </p>
        </div>
      </div>
    </div>
  );
}
