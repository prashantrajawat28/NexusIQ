import React, { useState } from 'react';
import { Lock, ArrowRight, ShieldCheck, Layers, AlertCircle } from 'lucide-react';
import { login, loginDemo } from '../api';

export default function LoginPage({ onAuthenticated }) {
  const [email, setEmail] = useState('admin@nexusiq.local');
  const [password, setPassword] = useState('');
  const [demoRole, setDemoRole] = useState('super_admin');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const data = await login(email, password);
      onAuthenticated(data.user, false);
    } catch (err) {
      setError(
        err.message ||
          'Authentication failed. Ensure the FastAPI backend is running on 127.0.0.1:8088 or use Interactive Demo Mode.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async () => {
    setError(null);
    const data = await loginDemo(demoRole);
    onAuthenticated(data.user, true);
  };

  return (
    <div className="flex min-h-screen w-full items-center justify-center bg-[#F8FAFC] p-6">
      <div className="grid w-full max-w-4xl grid-cols-1 overflow-hidden rounded-md border border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)] md:grid-cols-12">
        {/* Left Architectural Context Panel */}
        <div className="flex flex-col justify-between border-b border-[#1E293B] bg-[#0F172A] p-8 text-[#F8FAFC] md:col-span-5 md:border-b-0 md:border-r">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-sm bg-[#2563EB] font-display text-[14px] font-bold text-white">
                NX
              </div>
              <span className="font-display text-[18px] font-bold tracking-[-0.02em]">
                NexusIQ
              </span>
            </div>
            <h1 className="mt-8 font-display text-[24px] font-semibold leading-[32px] tracking-[-0.02em] text-[#F8FAFC]">
              Ask questions across all your company files and data
            </h1>
            <p className="mt-3 text-[14px] leading-[22px] text-[#94A3B8]">
              Upload PDFs, contracts, or Excel sheets and get instant answers with exact page
              citations and automatic charts—kept completely private to your team.
            </p>
          </div>

          <div className="mt-8 divide-y divide-[#1E293B] border-t border-[#1E293B] pt-4 text-[13px]">
            <div className="flex items-center justify-between py-2">
              <span className="text-[#94A3B8]">Documents</span>
              <span className="text-[#34D399]">Exact page citations</span>
            </div>
            <div className="flex items-center justify-between py-2">
              <span className="text-[#94A3B8]">Spreadsheets</span>
              <span className="text-[#38BDF8]">Read-only math &amp; charts</span>
            </div>
            <div className="flex items-center justify-between py-2">
              <span className="text-[#94A3B8]">Privacy</span>
              <span className="text-[#F8FAFC]">Private company workspace</span>
            </div>
          </div>
        </div>

        {/* Right Form Panel */}
        <div className="p-8 md:col-span-7">
          <div className="mb-6">
            <h2 className="font-display text-[20px] font-semibold tracking-[-0.015em] text-[#0F172A]">
              Sign in to NexusIQ
            </h2>
            <p className="mt-1 text-[13px] text-[#64748B]">
              Use your team account to access your private workspace.
            </p>
          </div>

          {error && (
            <div className="mb-4 flex items-start gap-2.5 rounded-sm border border-[#DC2626]/40 bg-[#DC2626]/5 px-3.5 py-2.5 text-[13px] text-[#DC2626]">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="nx-email" className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                Work Email
              </label>
              <input
                id="nx-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="nx-input w-full"
              />
            </div>

            <div>
              <label htmlFor="nx-password" className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                Password
              </label>
              <input
                id="nx-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="nx-input w-full"
              />
            </div>

            <button type="submit" disabled={loading} className="nx-btn-primary w-full">
              <Lock className="h-4 w-4" />
              <span>{loading ? 'Authenticating...' : 'Sign In to Live Backend'}</span>
            </button>
          </form>

          {/* Divider */}
          <div className="my-6 flex items-center gap-3">
            <div className="h-px flex-1 bg-[#E2E8F0]" />
            <span className="font-mono text-[12px] text-[#64748B]">OR EXPLORE OFFLINE</span>
            <div className="h-px flex-1 bg-[#E2E8F0]" />
          </div>

          {/* Interactive Demo Mode Card */}
          <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-[#2563EB]" />
                  <h3 className="font-display text-[14px] font-semibold text-[#0F172A]">
                    Interactive Demo Mode
                  </h3>
                </div>
                <p className="mt-1 text-[13px] text-[#475569]">
                  Explore sample documents, charts, page citations, and the website chat widget
                  instantly—no login required.
                </p>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <select
                aria-label="Demo RBAC Role"
                value={demoRole}
                onChange={(e) => setDemoRole(e.target.value)}
                className="nx-input w-full text-[13px] sm:flex-1"
              >
                <option value="super_admin">Role: super_admin (All 6 Screens)</option>
                <option value="admin">Role: admin (Company Admin)</option>
                <option value="member">Role: member (Screens 1-3)</option>
                <option value="viewer">Role: viewer (Screen 1 Only)</option>
              </select>
              <button
                type="button"
                onClick={handleDemoLogin}
                className="nx-btn-secondary flex-1 border-[#CBD5E1] font-semibold"
              >
                <ShieldCheck className="h-4 w-4 text-[#059669]" />
                <span>Launch Interactive Demo</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
