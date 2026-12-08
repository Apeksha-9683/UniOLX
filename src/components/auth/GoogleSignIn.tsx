import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { backendRequest, isBackendConfigured } from '../../api/backend';
import type { GoogleAuthInput, GoogleAuthResult } from '../../api/backend';
import { useAuth } from '../../context/AuthContext';
import { Modal } from '../ui/Modal';
import { Input } from '../ui/Input';
import { Button } from '../ui/Button';
import { useToast } from '../ui/Toast';

type GoogleIdentity = {
  initialize(options: { client_id: string; callback: (response: { credential?: string }) => void; auto_select: boolean; ux_mode: 'popup' }): void;
  renderButton(target: HTMLElement, options: { theme: 'outline'; size: 'large'; text: 'continue_with'; shape: 'rectangular'; width: number; logo_alignment: 'left' }): void;
};
const googleIdentity = () => (window as Window & { google?: { accounts?: { id?: GoogleIdentity } } }).google?.accounts?.id;
let googleScript: Promise<GoogleIdentity> | undefined;
function loadGoogle(): Promise<GoogleIdentity> {
  const loaded = googleIdentity();
  if (loaded) return Promise.resolve(loaded);
  if (!googleScript) {
    googleScript = new Promise<GoogleIdentity>((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      const fail = () => { script.remove(); reject(new Error('Google sign-in could not load. Check your network.')); };
      const timeout = window.setTimeout(fail, 15000);
      script.onload = () => { window.clearTimeout(timeout); const api = googleIdentity(); if (api) resolve(api); else fail(); };
      script.onerror = () => { window.clearTimeout(timeout); fail(); };
      document.head.appendChild(script);
    }).catch(err => { googleScript = undefined; throw err; });
  }
  return googleScript;
}

type NextStep = Exclude<GoogleAuthResult, { status: 'authenticated' }>;

export function GoogleSignIn() {
  const { googleLogin } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const target = useRef<HTMLDivElement>(null);
  const alive = useRef(false);
  const busyRef = useRef(false);
  const callback = useRef<(credential: string) => void>(() => {});
  const credential = useRef(''); // Google bearer credential stays in memory, never in localStorage or a URL.
  const [step, setStep] = useState<NextStep | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [college, setCollege] = useState('');
  const [cooldown, setCooldown] = useState(0);

  const submit = async (extra: Omit<GoogleAuthInput, 'id_token'> = {}) => {
    if (busyRef.current || !credential.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      const result = await googleLogin({ id_token: credential.current, ...extra });
      if (!alive.current) return;
      if (result.status === 'authenticated') {
        credential.current = '';
        setStep(null);
        setPassword('');
        setCode('');
        showToast('Signed in securely with Google.', 'success');
        navigate('/');
      } else {
        setStep(result);
        if (result.status === 'college_required') setCollege(result.colleges[0]?.id || '');
        if (result.status === 'otp_required') {
          setCollege(result.college_id);
          setCode('');
          setCooldown(60);
          if (extra.resend) showToast('Verification code sent.', 'success');
        }
      }
    } catch (err) {
      if (alive.current) setError(err instanceof Error ? err.message : 'Google sign-in failed.');
    } finally {
      busyRef.current = false;
      if (alive.current) setBusy(false);
    }
  };
  callback.current = (token: string) => {
    if (!alive.current || busyRef.current) return;
    credential.current = token;
    setStep(null);
    setPassword('');
    setCode('');
    setCollege('');
    void submit();
  };

  useEffect(() => {
    alive.current = true;
    let cancelled = false;
    if (!isBackendConfigured()) { setNotice('Google sign-in is available in normal mode only.'); return () => { alive.current = false; }; }
    backendRequest<{ client_id: string }>('/api/auth/google/config').then(async ({ client_id }) => {
      if (cancelled) return;
      if (!client_id) { setNotice('Google sign-in is not configured.'); return; }
      const api = await loadGoogle();
      if (cancelled || !target.current) return;
      api.initialize({ client_id, auto_select: false, ux_mode: 'popup', callback: r => {
        if (cancelled) return;
        if (r.credential) callback.current(r.credential);
        else setError('Google did not return a credential. Try again.');
      } });
      target.current.replaceChildren();
      api.renderButton(target.current, { theme: 'outline', size: 'large', text: 'continue_with', shape: 'rectangular', logo_alignment: 'left', width: Math.max(180, Math.min(380, Math.floor(target.current.clientWidth) - 8)) });
    }).catch(err => { if (!cancelled) setNotice(err instanceof Error ? err.message : 'Google sign-in is unavailable.'); });
    return () => { cancelled = true; alive.current = false; credential.current = ''; };
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown(value => Math.max(0, value - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const close = () => {
    if (busyRef.current) return;
    setStep(null); setError(''); setPassword(''); setCode(''); credential.current = '';
  };

  return <div className="space-y-3">
    <div className="flex items-center gap-3 text-xs font-medium text-[#8C827A]"><span className="h-px flex-1 bg-[#EFE6D8]"/>or continue with<span className="h-px flex-1 bg-[#EFE6D8]"/></div>
    <div ref={target} className={`mx-auto flex min-h-[54px] w-full max-w-[388px] items-center justify-center rounded-xl border border-[#C9C2B8] bg-white p-1 shadow-sm transition-shadow hover:shadow-md ${busy ? 'pointer-events-none opacity-60' : ''}`} />
    {notice && <p className="text-center text-xs text-[#6B625A]">{notice}</p>}
    {busy && !step && <p role="status" className="text-center text-xs text-[#6B625A]">Checking Google sign-in…</p>}
    {error && !step && <p role="alert" className="rounded-xl bg-[#FDE8E8] p-3 text-xs text-[#9B1C1C]">{error}</p>}
    <Modal isOpen={!!step} onClose={close} title={step?.status === 'password_required' ? 'Link your existing account' : step?.status === 'college_required' ? 'Choose your college' : 'Verify your college email'} maxWidth="sm">
      {step && <form className="space-y-4" onSubmit={e => {
        e.preventDefault();
        if (step.status === 'password_required') void submit({ password });
        if (step.status === 'college_required') void submit({ college_id: college });
        if (step.status === 'otp_required') void submit({ college_id: step.college_id, code });
      }}>
        <p className="break-all rounded-xl bg-[#FFF8EC] px-3 py-2 text-sm font-medium text-[#6B625A]">{step.email}</p>
        {step.status === 'password_required' && <>
          <p className="text-sm text-[#6B625A]">Confirm your existing UniOLX password once to securely link Google. Your account and listings stay the same.</p>
          <Input label="Existing UniOLX password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} maxLength={200} required disabled={busy} />
        </>}
        {step.status === 'college_required' && <>
          <label className="block text-sm text-[#6B625A]" htmlFor="google-college">Your institutional email matches these colleges.</label>
          <select id="google-college" className="w-full rounded-xl border border-[#E8DFD3] p-3 text-sm" value={college} onChange={e => setCollege(e.target.value)} required disabled={busy}>
            {step.colleges.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </>}
        {step.status === 'otp_required' && <>
          <p className="text-sm text-[#6B625A]">Enter the six-digit code sent to your college email. It expires in 10 minutes. No account is created until verification succeeds.</p>
          <Input label="College verification code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} required disabled={busy} />
          <button type="button" disabled={busy || cooldown > 0} className="text-xs font-semibold text-[#B45309] disabled:text-[#8C827A]" onClick={() => void submit({ college_id: step.college_id, resend: true })}>{cooldown ? `Resend in ${cooldown}s` : 'Resend code'}</button>
        </>}
        {error && <p role="alert" className="rounded-xl bg-[#FDE8E8] p-3 text-xs text-[#9B1C1C]">{error}</p>}
        <Button type="submit" fullWidth isLoading={busy} disabled={busy}>{step.status === 'password_required' ? 'Link and sign in' : step.status === 'college_required' ? 'Send verification code' : 'Verify and sign in'}</Button>
      </form>}
    </Modal>
  </div>;
}
