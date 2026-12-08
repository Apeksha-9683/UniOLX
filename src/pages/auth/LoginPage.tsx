import React, { useState } from 'react';
import { requestPasswordReset, completePasswordReset } from '../../api/backend';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../components/ui/Toast';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { GoogleSignIn } from '../../components/auth/GoogleSignIn';
import {
  Mail,
  Lock,
  ArrowRight,
  ShieldCheck,
  HelpCircle,
  KeyRound,
  CheckCircle2
} from 'lucide-react';
import {
  CampusDoodleBicycle,
  CampusDoodleBook,
  CampusDoodleChai
} from '../../components/ui/CampusDoodles';

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const { login, user, setPendingEmail } = useAuth();
  const { showToast } = useToast();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  // Forgot password modal state
  const [isForgotModalOpen, setIsForgotModalOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState('');
  const [resetSuccess, setResetSuccess] = useState(false);
  const [resetCode, setResetCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [resetBusy, setResetBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (!email.trim() || !password.trim()) {
      setError('Please provide your college email and password.');
      return;
    }

    setIsLoading(true);
    const res = await login(email, password);
    setIsLoading(false);

    if (res.success && res.user) {
      if (!res.user.isVerified) {
        showToast('Please verify your college email address with the OTP code.', 'info');
        navigate('/verify');
      } else {
        showToast('Welcome back! Signed in with institutional credentials.', 'success');
        navigate('/');
      }
    } else {
      setError(res.error || 'Invalid credentials or college domain.');
      showToast(res.error || 'Failed to sign in', 'error');
      if (res.code === 'EMAIL_NOT_VERIFIED') {
        setPendingEmail(email);
        navigate(`/verify?email=${encodeURIComponent(email)}`);
      }
    }
  };

  const handleResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (resetBusy) return;
    if (resetSuccess && newPassword !== confirmPassword) {
      showToast('Passwords do not match.', 'error');
      return;
    }
    setResetBusy(true);
    try {
      if (!resetSuccess) {
        const result = await requestPasswordReset(resetEmail.trim());
        setResetSuccess(true);
        showToast(result.message, 'info');
      } else {
        const result = await completePasswordReset(resetEmail.trim(), resetCode, newPassword);
        showToast(result.message, 'success');
        setEmail(resetEmail.trim());
        setPassword('');
        setIsForgotModalOpen(false);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Password recovery failed.', 'error');
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <div className="max-w-md mx-auto w-full px-4">
      <div className="bg-white rounded-2xl p-6 sm:p-8 border border-[#E8DFD3] shadow-xl shadow-[#FFC72C]/10 space-y-6">
        {/* Header */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#DEF7EC] text-[#03543F] font-bold text-xs border border-[#84E1BC]">
            <ShieldCheck className="w-3.5 h-3.5 text-[#0E9F6E]" />
            <span>Institutional Sign In</span>
          </div>

          <h1 className="text-2xl sm:text-3xl font-semibold text-[#1F1A17] tracking-tight">
            Welcome to UniOLX
          </h1>

          <p className="text-xs sm:text-sm text-[#6B625A]">
            Log in with your university credentials to buy, sell, and chat on campus
          </p>
        </div>

        {/* Error banner */}
        {error && (
          <div className="p-3 rounded-2xl bg-[#FDE8E8] border border-[#F8B4B4] text-xs text-[#9B1C1C]">
            {error}
          </div>
        )}

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="College Institutional Email"
            type="email"
            placeholder="e.g. student@college.edu.in"
            icon={<Mail className="w-4 h-4" />}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            helperText="Use your official college email"
            required
          />

          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="block text-xs font-semibold uppercase tracking-wider text-[#6B625A]">
                Password
              </label>
              <button
                type="button"
                onClick={() => {
                  setResetEmail(email);
                  setResetSuccess(false);
                  setResetCode('');
                  setNewPassword('');
                  setConfirmPassword('');
                  setIsForgotModalOpen(true);
                }}
                className="text-xs font-bold text-[#FF7A1A] hover:underline cursor-pointer"
              >
                Forgot password?
              </button>
            </div>
            <Input
              type="password"
              placeholder="••••••••"
              icon={<Lock className="w-4 h-4" />}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <div className="pt-2 space-y-3">
            <Button
              type="submit"
              variant="primary"
              fullWidth
              size="lg"
              isLoading={isLoading}
              icon={<ArrowRight className="w-5 h-5" />}
            >
              Login
            </Button>

            <div className="relative flex py-2 items-center">
              <div className="flex-grow border-t border-[#EFE6D8]" />
              <span className="flex-shrink mx-3 text-xs uppercase font-bold text-[#8C827A]">
                Don't have an account?
              </span>
              <div className="flex-grow border-t border-[#EFE6D8]" />
            </div>

            <Link
              to="/register"
              className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-2xl border-2 border-[#FF7A1A] bg-white hover:bg-[#FFF3D6] text-[#FF7A1A] font-extrabold text-sm transition-all shadow-xs active:scale-98"
            >
              <span>Create account</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </form>
        <GoogleSignIn />
      </div>

      {/* Forgot Password Modal */}
      <Modal
        isOpen={isForgotModalOpen}
        onClose={() => setIsForgotModalOpen(false)}
        title="Reset Campus Password"
        subtitle="Recover your account using your registered college email"
      >
        <form onSubmit={handleResetSubmit} className="space-y-4 py-2">
          <Input label="Registered College Email" type="email" value={resetEmail}
            onChange={e => setResetEmail(e.target.value)} required disabled={resetSuccess || resetBusy} />
          {resetSuccess && <>
            <p className="text-sm text-[#6B625A]">If your account is verified, check your inbox for a six-digit code. The code expires in 10 minutes.</p>
            <Input label="Recovery code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={resetCode} onChange={e => setResetCode(e.target.value)} required />
            <Input label="New password" type="password" autoComplete="new-password" minLength={6} maxLength={200} value={newPassword} onChange={e => setNewPassword(e.target.value)} required />
            <Input label="Confirm password" type="password" autoComplete="new-password" minLength={6} maxLength={200} value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} required />
            <button type="button" disabled={resetBusy} className="text-sm text-[#FF7A1A]" onClick={() => { setResetSuccess(false); setResetCode(''); }}>Change email or request another code</button>
          </>}
          <Button type="submit" variant="primary" fullWidth isLoading={resetBusy} disabled={resetBusy}>
            {resetSuccess ? 'Reset password' : 'Send recovery code'}
          </Button>
        </form>
      </Modal>
    </div>
  );
};
