import Icon from "./Icons";

const STYLES = {
  primary: "bg-sonali text-[#10302F] hover:brightness-105 shadow-[0_6px_0_0_rgb(var(--ink)/.85)] active:translate-y-[3px] active:shadow-[0_3px_0_0_rgb(var(--ink)/.85)]",
  secondary: "bg-surface text-ink border-2 border-line hover:border-paddy",
  ghost: "text-ink hover:bg-surface/70",
};
export default function Button({ variant = "primary", icon, children, className = "", ...props }) {
  return (
    <button {...props} className={`inline-flex min-h-[52px] items-center justify-center gap-2.5 rounded-2xl px-6 text-lg font-bold transition disabled:cursor-not-allowed disabled:opacity-55 ${STYLES[variant]} ${className}`}>
      {icon && <Icon name={icon} size={22} />}{children}
    </button>
  );
}
