export function LogoMark({ className = "size-10" }: { className?: string }) {
  return (
    <div className={`${className} rounded-xl brand-grad grid place-items-center shadow-brand shrink-0`}>
      <svg viewBox="-16 -16 32 32" className="w-[62%] h-[62%]" aria-hidden>
        <g fill="#fff" opacity=".95">
          {[0, 72, 144, 216, 288].map((r) => (
            <ellipse key={r} rx="5.2" ry="8" cy="-7.5" transform={`rotate(${r})`} />
          ))}
        </g>
        <circle r="4.2" fill="#e2337a" />
        <circle r="2" fill="#ffd2e6" />
      </svg>
    </div>
  );
}
