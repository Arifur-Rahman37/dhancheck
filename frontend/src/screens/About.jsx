import { Notice, Page } from "../ui/kit";
import { ABOUT } from "../about";
import { useLang } from "../i18n";

export default function About() {
  const { lang } = useLang();
  const doc = ABOUT[lang];
  return (
    <Page title={doc.title}>
      <Notice tone="amber">{doc.intro}</Notice>
      <section className="mt-5" aria-labelledby="about-credits">
        <h2 id="about-credits" className="text-lg font-bold">{doc.creditsTitle}</h2>
        <p className="mt-1 text-[16px] leading-relaxed">{doc.creditsNote}</p>
        <ul className="mt-3 space-y-3">
          {doc.credits.map(([name, text]) => (
            <li key={name} className="rounded-xl border border-line bg-surface p-3.5"><p className="font-bold">{name}</p><p className="mt-0.5 text-[16px] leading-relaxed">{text}</p></li>
          ))}
        </ul>
      </section>
      <div className="mt-5 space-y-5">{doc.sections.map(([h, p]) => <div key={h}><h2 className="text-lg font-bold">{h}</h2><p className="mt-1 whitespace-pre-line text-[16px] leading-relaxed">{p}</p></div>)}</div>
    </Page>
  );
}
