// Confidence shown as ten rice grains: the filled ones are how sure the model is.
export default function Grains({ value, label, color = "sonali" }) {
  const filled = Math.max(0, Math.min(10, Math.round(value * 10)));
  return (
    <div role="img" aria-label={label} className="flex items-end gap-1.5">
      {Array.from({ length: 10 }, (_, i) => (
        <svg key={i} viewBox="0 0 14 30" className="h-8 w-[14px] sm:h-9" style={{ transform: `rotate(${(i - 4.5) * 2.2}deg)` }}>
          <path d="M7 1C12.5 8.5 12.5 21.5 7 29 1.5 21.5 1.5 8.5 7 1Z"
            fill={i < filled ? `rgb(var(--${color}))` : "none"} stroke={`rgb(var(--${color}))`} strokeWidth="1.6" opacity={i < filled ? 1 : 0.45} />
          {i < filled && <path d="M7 5v21" stroke="rgb(var(--surface))" strokeWidth="1" opacity=".45" />}
        </svg>
      ))}
    </div>
  );
}
