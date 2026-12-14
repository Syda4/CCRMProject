import { useState, type FormEvent } from "react";
import { Award } from "lucide-react";
import { Link } from "react-router-dom";
import { apiFetch } from "../lib/api";
import type { CertificateVerification } from "../types/api";

export function CertificateVerifyPage() {
  const [code, setCode] = useState("");
  const [result, setResult] = useState<CertificateVerification | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setResult(null);
    try {
      const data = await apiFetch<CertificateVerification>(`/certificates/${encodeURIComponent(code.trim())}`);
      setResult(data);
    } catch {
      setError("No valid certificate matches that code.");
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-stone-100 p-6">
      <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-700 text-white">
            <Award className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-stone-900">Certificate Verification</h1>
            <p className="text-xs text-stone-600">Confirm student workshop and event credentials</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <input
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="CCRM-A1B2C3D4E5F6"
            className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-sm text-stone-900"
          />
          <button
            type="submit"
            className="w-full rounded-lg bg-teal-700 py-2.5 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            Verify Credential
          </button>
        </form>

        {result && (
          <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950">
            <div className="font-bold">{result.student_name}</div>
            <div className="text-xs text-emerald-900">{result.college_name}</div>
            <div className="mt-2 text-xs">
              Event <span className="font-semibold">{result.event_title}</span>
            </div>
            <div className="font-mono text-xs text-emerald-900">Issued {result.certificate_code}</div>
          </div>
        )}
        {error && <div className="mt-4 text-xs font-medium text-rose-800">{error}</div>}

        <div className="mt-6 border-t border-stone-100 pt-4 text-center text-xs">
          <Link to="/login" className="font-medium text-teal-800 underline-offset-4 hover:underline">
            Back to CCRM Sign In
          </Link>
        </div>
      </div>
    </div>
  );
}
