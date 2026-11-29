import React from 'react';
import { Link } from 'react-router-dom';

export const LegalPage: React.FC = () => {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-[#1a1a2e] via-[#16213e] to-[#0f3460] p-6">
      <div className="w-full max-w-2xl bg-white/10 backdrop-blur-md border border-white/10 rounded-2xl p-8 shadow-2xl text-slate-200 space-y-6">
        <div className="border-b border-white/10 pb-4">
          <h1 className="text-2xl font-bold text-white">Legal &amp; Privacy Information</h1>
        </div>

        <section className="space-y-2 text-sm">
          <h2 className="text-lg font-semibold text-white">1. Privacy Policy</h2>
          <p>
            This application (&ldquo;Portfolio Dashboard&rdquo;) values your privacy. This policy explains how we handle
            your information when you use our services.
          </p>
          <ul className="list-disc pl-5 space-y-1 text-slate-300">
            <li>
              <strong>Data Collection:</strong> We only collect your email address, name, and profile picture provided
              by your chosen login provider (Google, GitHub, or Facebook) via OAuth.
            </li>
            <li>
              <strong>Data Usage:</strong> Your information is used strictly for authentication purposes and to
              personalize your dashboard experience.
            </li>
            <li>
              <strong>Data Sharing:</strong> We do not sell, trade, or otherwise transfer your personal information to
              outside parties.
            </li>
            <li>
              <strong>Data Security:</strong> We implement security measures to maintain the safety of your personal
              information.
            </li>
          </ul>
        </section>

        <section className="space-y-2 text-sm border-t border-white/10 pt-4">
          <h2 className="text-lg font-semibold text-white">2. User Data Deletion Instructions</h2>
          <p>You have the right to request the deletion of your account and associated data at any time.</p>
          <ol className="list-decimal pl-5 space-y-1 text-slate-300">
            <li>
              Send an email to the developer at <strong>kaizhang@yahoo.com</strong> with the subject &ldquo;Data
              Deletion Request&rdquo;.
            </li>
            <li>Include the email address associated with your account.</li>
            <li>We will process your request and delete all your data from our database within 72 hours.</li>
          </ol>
          <p className="text-xs italic text-slate-400">
            Once deleted, your portfolio data and login history cannot be recovered.
          </p>
        </section>

        <div className="pt-2">
          <Link
            to="/login"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold transition-colors"
          >
            Back to Login
          </Link>
        </div>
      </div>
    </div>
  );
};
