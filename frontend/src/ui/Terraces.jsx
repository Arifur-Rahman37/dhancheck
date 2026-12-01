// Paddy terraces: quiet layered bands that ground the home screen.
export default function Terraces() {
  return (
    <svg viewBox="0 0 1200 160" preserveAspectRatio="none" aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 h-28 w-full sm:h-40">
      <path d="M0 70C200 30 400 100 600 62S1000 20 1200 66V160H0Z" fill="rgb(var(--sprout) / .16)" />
      <path d="M0 100C240 64 420 130 650 98S1020 66 1200 104V160H0Z" fill="rgb(var(--paddy) / .22)" />
      <path d="M0 130C220 106 460 150 700 126S1040 108 1200 134V160H0Z" fill="rgb(var(--paddy) / .35)" />
    </svg>
  );
}
