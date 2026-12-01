import { Notice, Page } from "../ui/kit";
import { LEGAL } from "../legal";
import { useLang } from "../i18n";

export default function Legal({ kind }) {
  const { lang, t } = useLang();
  const doc = LEGAL[kind][lang];
  return (
    <Page title={doc.title}>
      <Notice>{t.legalDraft}</Notice>
      <div className="space-y-5">{doc.sections.map(([h, p]) => <div key={h}><h2 className="text-lg font-bold">{h}</h2><p className="mt-1 text-[16px] leading-relaxed">{p}</p></div>)}</div>
    </Page>
  );
}
