import Button from "../ui/Button";
import LeafArt from "../ui/LeafArt";
import Terraces from "../ui/Terraces";
import Icon from "../ui/Icons";
import LinkButton from "../ui/LinkButton";
import OfflineCard from "./Offline";
import { useLang } from "../i18n";

export default function Home({ go }) {
  const { t } = useLang();
  return (
    <section className="relative min-h-[calc(100dvh-4.5rem)] overflow-hidden pb-40 sm:pb-52">
      <div className="mx-auto grid max-w-5xl gap-x-12 gap-y-8 px-5 pt-8 lg:grid-cols-[1.05fr_.95fr] lg:pt-16">
        <div className="lg:col-start-1 lg:row-start-1 lg:self-end">
          <h1 className="font-display bn-lh text-[2.35rem] font-extrabold leading-[1.1] tracking-tight sm:text-6xl">{t.heroTitle}</h1>
          <p className="mt-5 max-w-md text-lg leading-relaxed text-muted">{t.heroSub}</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Button icon="camera" onClick={() => go("capture")}>{t.ctaCheck}</Button>
            <Button variant="secondary" icon="history" onClick={() => go("history")}>{t.ctaHistory}</Button>
            <LinkButton to="/assistant" icon="chat">{t.navAssistant}</LinkButton>
            <LinkButton to="/experts" icon="users">{t.navExperts}</LinkButton>
          </div>
        </div>
        <div className="pb-8 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-center"><LeafArt /></div>
        <ul className="max-w-md space-y-3.5 lg:col-start-1 lg:row-start-2">
          {[t.fact1, t.fact2, t.fact3].map((f, i) => (
            <li key={i} className="flex gap-3 text-[15px] leading-snug">
              <Icon name={i === 2 ? "shield" : i === 1 ? "alert" : "leaf"} size={20} className="mt-0.5 shrink-0 text-paddy" />
              <span>{f}</span>
            </li>
          ))}
        </ul>
        <div className="lg:col-start-1 lg:row-start-3"><OfflineCard /></div>
      </div>
      <Terraces />
    </section>
  );
}
