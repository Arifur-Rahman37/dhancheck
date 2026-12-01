import { useEffect, useState } from "react";
import Button from "../ui/Button";
import { Card, ErrorNote, Notice, Page, SelectInput, TextInput, useAction, Small } from "../ui/kit";
import { api } from "../api";
import { useAuth } from "../auth";
import { useConfig } from "../config";
import { useLang } from "../i18n";
import { Link, navigate, safeNext } from "../router";
import { homeFor } from "../roles";

export function UpazilaSelect({ id = "upazila", value, onChange, required }) {
  const { t } = useLang();
  const { upazilas } = useConfig();
  return (
    <SelectInput id={id} label={t.upazilaLabel} value={value || ""} onChange={(e) => onChange(e.target.value)} required={required}>
      <option value="">{t.chooseUpazila}</option>
      {upazilas.map((u) => <option key={u.upazila} value={u.upazila}>{t.upazilaOf.replace("{u}", u.upazila).replace("{d}", u.district)}</option>)}
    </SelectInput>
  );
}

export function Login({ next }) {
  const { t } = useLang();
  const auth = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const submit = async (e) => {
    e.preventDefault();
    const u = await run(() => auth.login(email.trim(), password));
    if (u) navigate(safeNext(next) || homeFor(u.role));
  };
  return (
    <Page title={t.loginTitle}>
      <form onSubmit={submit} noValidate>
        <ErrorNote error={error} />
        <TextInput id="email" type="email" autoComplete="email" label={t.email} value={email} onChange={(e) => setEmail(e.target.value)} required />
        <TextInput id="password" type="password" autoComplete="current-password" label={t.password} value={password} onChange={(e) => setPassword(e.target.value)} required />
        <Button type="submit" className="mt-2 w-full" disabled={busy || !email || !password}>{t.signIn}</Button>
      </form>
      <p className="mt-5 text-[15px]"><Link to="/forgot" className="font-bold text-paddy underline">{t.forgotLink}</Link></p>
      <p className="mt-2 text-[15px]">{t.noAccount} <Link to="/register" query={{ next }} className="font-bold text-paddy underline">{t.navRegister}</Link></p>
    </Page>
  );
}

export function Register({ next }) {
  const { t, lang } = useLang();
  const auth = useAuth();
  const [f, setF] = useState({ name: "", email: "", password: "", upazila: "", language: lang });
  const [agree, setAgree] = useState(false);
  const [localErr, setLocalErr] = useState(null);
  const { busy, error, run } = useAction();
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async (e) => {
    e.preventDefault();
    if (!agree) { setLocalErr({ kind: "must_agree", message: t.mustAgree }); return; }
    setLocalErr(null);
    const u = await run(() => auth.register({ ...f, name: f.name.trim(), email: f.email.trim(), upazila: f.upazila || undefined }));
    if (u) navigate(safeNext(next) || "/");
  };
  return (
    <Page title={t.regTitle} sub={t.regSub}>
      <form onSubmit={submit} noValidate>
        <ErrorNote error={localErr || error} />
        <TextInput id="name" label={t.fullName} value={f.name} onChange={set("name")} required autoComplete="name" />
        <TextInput id="email" type="email" label={t.email} value={f.email} onChange={set("email")} required autoComplete="email" />
        <TextInput id="password" type="password" label={t.password} hint={t.pwHint} value={f.password} onChange={set("password")} required autoComplete="new-password" />
        <UpazilaSelect value={f.upazila} onChange={(v) => setF((x) => ({ ...x, upazila: v }))} />
        <SelectInput id="language" label={t.prefLang} value={f.language} onChange={set("language")}>
          <option value="bn">{t.langBn}</option><option value="en">{t.langEn}</option>
        </SelectInput>
        <label className="mb-5 flex items-start gap-3 text-[15px]">
          <input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
          <span>{t.agreeTerms} <Link to="/privacy" className="font-bold text-paddy underline">{t.navPrivacy}</Link> · <Link to="/terms" className="font-bold text-paddy underline">{t.navTerms}</Link></span>
        </label>
        <Button type="submit" className="w-full" disabled={busy || !f.name || !f.email || !f.password}>{t.createAccount}</Button>
      </form>
      <p className="mt-5 text-[15px]">{t.haveAccount} <Link to="/login" query={{ next }} className="font-bold text-paddy underline">{t.navLogin}</Link></p>
    </Page>
  );
}

export function Forgot() {
  const { t } = useLang();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(null);
  const { busy, error, run } = useAction();
  const submit = async (e) => { e.preventDefault(); const r = await run(() => api.forgot(email.trim())); if (r) setSent(r); };
  return (
    <Page title={t.forgotTitle} sub={t.forgotBody}>
      <form onSubmit={submit} noValidate>
        <ErrorNote error={error} />
        <TextInput id="email" type="email" label={t.email} value={email} onChange={(e) => setEmail(e.target.value)} required />
        <Button type="submit" className="w-full" disabled={busy || !email}>{t.sendLink}</Button>
      </form>
      {sent && (
        <Notice tone="green" className="mt-5">
          <p>{t.forgotSent}</p>
          {sent.dev_reset_token && <p className="mt-2"><Link to="/reset" query={{ token: sent.dev_reset_token }} className="font-bold text-paddy underline">{t.demoResetLink}</Link></p>}
        </Notice>
      )}
    </Page>
  );
}

export function Reset({ token: initial }) {
  const { t } = useLang();
  const [token, setToken] = useState(initial || "");
  const [pw, setPw] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  useEffect(() => { if (initial) setToken(initial); }, [initial]);
  const submit = async (e) => { e.preventDefault(); const r = await run(() => api.reset(token.trim(), pw)); if (r) setDone(true); };
  if (done) return <Page title={t.resetTitle}><Notice tone="green">{t.resetDone}</Notice><Link to="/login" className="font-bold text-paddy underline">{t.navLogin}</Link></Page>;
  return (
    <Page title={t.resetTitle}>
      <form onSubmit={submit} noValidate>
        <ErrorNote error={error} />
        {!initial && <TextInput id="token" label={t.resetCode} value={token} onChange={(e) => setToken(e.target.value)} required />}
        <TextInput id="newpw" type="password" label={t.newPassword} hint={t.pwHint} value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" required />
        <Button type="submit" className="w-full" disabled={busy || !token || !pw}>{t.resetDo}</Button>
      </form>
    </Page>
  );
}

export function Account() {
  const { t } = useLang();
  const auth = useAuth();
  const u = auth.user;
  const [f, setF] = useState({ name: u?.name || "", upazila: u?.upazila || "", language: u?.language || "bn", share_default: !!u?.share_default });
  const [ok, setOk] = useState(false);
  const [pw, setPw] = useState("");
  const [confirming, setConfirming] = useState(false);
  const save = useAction();
  const del = useAction();
  if (!u) return null;
  const submit = async (e) => {
    e.preventDefault(); setOk(false);
    const r = await save.run(() => api.updateMe({ name: f.name.trim(), upazila: f.upazila || undefined, language: f.language, share_default: f.share_default }));
    if (r) { auth.setUser(r); setOk(true); }
  };
  const remove = async (e) => {
    e.preventDefault();
    const r = await del.run(async () => { await api.deleteMe(pw); return true; });
    if (r) { auth.logout(); navigate("/"); }
  };
  return (
    <Page title={t.accountTitle} sub={`${u.email} · ${t[`role_${u.role}`]}`}>
      <form onSubmit={submit}>
        <ErrorNote error={save.error} />
        {ok && <Notice tone="green">{t.profileSaved}</Notice>}
        <TextInput id="name" label={t.fullName} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
        <UpazilaSelect value={f.upazila} onChange={(v) => setF({ ...f, upazila: v })} />
        <SelectInput id="language" label={t.prefLang} value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}>
          <option value="bn">{t.langBn}</option><option value="en">{t.langEn}</option>
        </SelectInput>
        {u.role === "farmer" && (
          <label className="mb-5 flex items-start gap-3 text-[15px]">
            <input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={f.share_default} onChange={(e) => setF({ ...f, share_default: e.target.checked })} />
            <span><b>{t.shareDefault}</b><span className="mt-1 block text-muted">{t.shareDefaultHint}</span></span>
          </label>
        )}
        <Button type="submit" className="w-full" disabled={save.busy}>{t.saveProfile}</Button>
      </form>
      <Card className="mt-10 border-chilli/40">
        <h2 className="text-lg font-bold text-chilli">{t.dangerTitle}</h2>
        <p className="mt-1 text-[15px] text-muted">{t.dangerBody}</p>
        {!confirming ? <Small variant="danger" className="mt-3" onClick={() => setConfirming(true)}>{t.deleteDo}</Small> : (
          <form onSubmit={remove} className="mt-3">
            <ErrorNote error={del.error} />
            <TextInput id="delpw" type="password" label={t.deleteConfirmPw} value={pw} onChange={(e) => setPw(e.target.value)} required />
            <div className="flex gap-2"><Small variant="danger" type="submit" disabled={del.busy || !pw}>{t.deleteDo}</Small><Small onClick={() => setConfirming(false)}>{t.cancel}</Small></div>
          </form>
        )}
      </Card>
    </Page>
  );
}
