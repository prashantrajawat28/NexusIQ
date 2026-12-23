import React, { useState } from 'react';
import { Lock, AlertCircle, LogOut, ShieldCheck } from 'lucide-react';
import { changePassword } from '../api';
import NexusLogo from './NexusLogo';

export default function ForcePasswordChange({ user, onComplete, onLogout }) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    if (newPassword === currentPassword) {
      setError('New password must be different from your temporary password.');
      return;
    }

    setSubmitting(true);
    try {
      const data = await changePassword(currentPassword, newPassword);
      if (data?.user) {
        onComplete(data.user);
      }
    } catch (err) {
      setError(err.message || 'Could not update password.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen w-full items-center justify-center bg-[#F8FAFC] p-6">
      <div className="w-full max-w-md overflow-hidden rounded-md border border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_4px_16px_rgba(15,23,42,0.06)]">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#0F172A] px-6 py-4 text-[#F8FAFC]">
          <div className="flex items-center gap-2.5">
            <NexusLogo className="h-7 w-7 shrink-0" variant="blue" />
            <div>
              <div className="font-display text-[15px] font-bold">Set Your New Password</div>
              <div className="text-[12px] text-[#94A3B8]">{user?.email}</div>
            </div>
          </div>
          <ShieldCheck className="h-5 w-5 text-[#34D399]" />
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-6">
          <p className="text-[13px] leading-[20px] text-[#475569]">
            Your admin created this account with a temporary password. Choose a new personal
            password to unlock your workspace.
          </p>

          {error && (
            <div className="flex items-start gap-2 rounded-sm border border-[#DC2626]/40 bg-[#DC2626]/5 px-3 py-2 text-[13px] text-[#DC2626]">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
              Temporary Password
            </label>
            <input
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="nx-input w-full"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
              New Password (min. 8 characters)
            </label>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="nx-input w-full"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
              Confirm New Password
            </label>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="nx-input w-full"
            />
          </div>

          <div className="flex items-center justify-between gap-3 pt-2">
            <button
              type="button"
              onClick={onLogout}
              className="nx-btn-secondary inline-flex items-center gap-1.5 text-[13px]"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="nx-btn-primary inline-flex items-center gap-1.5 text-[13px]"
            >
              <Lock className="h-3.5 w-3.5" />
              <span>{submitting ? 'Updating...' : 'Save & Continue'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
