import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CalendarDays, FileSpreadsheet, UploadCloud } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StatusPill } from "../components/Badges";
import { ApiError, apiFetch } from "../lib/api";
import type {
  CertificateVerification,
  College,
  EventItem,
  PagedResponse,
  RosterImportJob,
} from "../types/api";

export function EventsPage() {
  const qc = useQueryClient();
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const [selectedEventId, setSelectedEventId] = useState("");
  const [rosterFile, setRosterFile] = useState<File | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const [certCode, setCertCode] = useState("");
  const [certResult, setCertResult] = useState<CertificateVerification | null>(null);
  const [certError, setCertError] = useState<string | null>(null);

  const { data: collegesResp } = useQuery({
    queryKey: ["colleges", "dropdown"],
    queryFn: () => apiFetch<PagedResponse<College>>("/colleges?limit=100"),
  });

  const { data: eventsResp } = useQuery({
    queryKey: ["events"],
    queryFn: () => apiFetch<PagedResponse<EventItem>>("/events?limit=50"),
  });

  const { data: activeJob } = useQuery({
    queryKey: ["roster-job", activeJobId],
    enabled: Boolean(activeJobId),
    queryFn: () => apiFetch<RosterImportJob>(`/roster-imports/${activeJobId}`),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "processing" ? 2000 : false;
    },
  });

  const uploadRosterMutation = useMutation({
    mutationFn: async () => {
      if (!selectedCollegeId || !rosterFile) {
        throw new Error("Select a college and choose a CSV/XLSX roster file");
      }
      const formData = new FormData();
      formData.append("file", rosterFile);
      const qs = selectedEventId ? `?event_id=${selectedEventId}` : "";
      return apiFetch<RosterImportJob>(`/colleges/${selectedCollegeId}/roster-imports${qs}`, {
        method: "POST",
        body: formData,
      });
    },
    onSuccess: (job) => {
      setActiveJobId(job.id);
      setRosterFile(null);
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  async function handleVerifyCertificate(e: FormEvent) {
    e.preventDefault();
    setCertError(null);
    setCertResult(null);
    try {
      const res = await apiFetch<CertificateVerification>(`/certificates/${encodeURIComponent(certCode.trim())}`);
      setCertResult(res);
    } catch {
      setCertError("Certificate code not found");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-stone-900">Events, Workshops & Batch Rosters</h1>
        <p className="text-sm text-stone-500">
          Manage campus workshops, upload CSV/XLSX student rosters, and verify issued certificates
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Events Directory */}
        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs lg:col-span-2">
          <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-stone-900">
            <CalendarDays className="h-4 w-4 text-teal-700" />
            Scheduled Events ({eventsResp?.total ?? 0})
          </h2>
          <div className="divide-y divide-stone-100">
            {eventsResp?.items.map((ev) => (
              <div key={ev.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <div className="font-semibold text-stone-900">{ev.title}</div>
                  <div className="text-xs text-stone-500">
                    {ev.event_type.replaceAll("_", " ")} • {ev.mode.replaceAll("_", " ")} •{" "}
                    {new Date(ev.start_at).toLocaleString()}
                  </div>
                  {ev.feedback_summary?.responses ? (
                    <div className="mt-1 text-xs font-medium text-emerald-700">
                      Rating: {ev.feedback_summary.avg_rating}/5 • NPS: {ev.feedback_summary.nps} (
                      {ev.feedback_summary.responses} responses)
                    </div>
                  ) : null}
                </div>
                <StatusPill value={ev.status} />
              </div>
            ))}
          </div>
        </div>

        {/* Batch Roster Uploader + Live Job Tracker */}
        <div className="space-y-6">
          <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
            <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-stone-900">
              <FileSpreadsheet className="h-4 w-4 text-teal-700" />
              Bulk Student Roster Upload
            </h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                uploadRosterMutation.mutate();
              }}
              className="space-y-3"
            >
              <select
                required
                value={selectedCollegeId}
                onChange={(e) => setSelectedCollegeId(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-xs"
              >
                <option value="">Select Partner College...</option>
                {collegesResp?.items.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.code})
                  </option>
                ))}
              </select>

              <select
                value={selectedEventId}
                onChange={(e) => setSelectedEventId(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-xs"
              >
                <option value="">Optional: Auto-enroll in Event...</option>
                {eventsResp?.items.map((ev) => (
                  <option key={ev.id} value={ev.id}>
                    {ev.title}
                  </option>
                ))}
              </select>

              <input
                type="file"
                accept=".csv,.xlsx,.xlsm"
                required
                onChange={(e) => setRosterFile(e.target.files?.[0] ?? null)}
                className="w-full rounded-lg border border-dashed border-stone-300 p-2 text-xs"
              />

              <button
                type="submit"
                disabled={uploadRosterMutation.isPending}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-teal-700 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                <UploadCloud className="h-4 w-4" />
                {uploadRosterMutation.isPending ? "Uploading Roster..." : "Upload & Process Roster"}
              </button>
            </form>

            {uploadRosterMutation.error && (
              <div className="mt-3 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {uploadRosterMutation.error instanceof ApiError
                  ? uploadRosterMutation.error.message
                  : uploadRosterMutation.error.message}
              </div>
            )}

            {activeJob && (
              <div className="mt-4 space-y-2 rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Job Status</span>
                  <StatusPill value={activeJob.status} />
                </div>
                <div className="font-mono text-stone-600">
                  Total: {activeJob.total_rows} • Succeeded: {activeJob.success_rows} • Failed:{" "}
                  {activeJob.failed_rows}
                </div>
                {activeJob.error_report.length > 0 && (
                  <ul className="max-h-28 space-y-1 overflow-y-auto text-[11px] text-rose-700">
                    {activeJob.error_report.map((err) => (
                      <li key={`${err.row}-${err.reason}`}>
                        Row {err.row}: {err.reason}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          {/* Certificate Verification */}
          <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
            <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-stone-900">
              <Award className="h-4 w-4 text-emerald-700" />
              Certificate Verification
            </h2>
            <form onSubmit={handleVerifyCertificate} className="flex gap-2">
              <input
                required
                value={certCode}
                onChange={(e) => setCertCode(e.target.value)}
                placeholder="CCRM-XXXXXXXXXXXX"
                className="flex-1 rounded-lg border border-stone-300 px-3 py-1.5 font-mono text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-stone-800"
              >
                Verify
              </button>
            </form>
            {certResult && (
              <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
                <div className="font-bold">{certResult.student_name}</div>
                <div>{certResult.college_name}</div>
                <div className="mt-1 text-emerald-800">Event: {certResult.event_title}</div>
              </div>
            )}
            {certError && <div className="mt-2 text-xs text-rose-700">{certError}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
