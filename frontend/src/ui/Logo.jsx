export default function Logo({ size = 36 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#0F2F2E" />
      <path d="M14 48C14 26 30 14 50 14c0 22-14 36-36 34Z" fill="#7BB241" />
      <path d="M18 44C28 34 38 26 46 19" stroke="#0F2F2E" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      <path d="M42 40c3-6 9-8 12-8-1 6-5 11-12 8Z" fill="#E5A834" />
    </svg>
  );
}
