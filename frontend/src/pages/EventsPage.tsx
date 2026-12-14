import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CalendarDays, FileSpreadsheet, Plus, UploadCloud, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type {
  CertificateVerification,
  College,
  EventItem,
  MoU,
  PagedResponse,
  RosterImportJob,
  StudentEngagement,
  StudentItem,
} from "../types/api";

export function EventsPage() {
  const { user } = useAuth();
  const canWriteEvents = hasPermission(user?.role, "events:write");
  const canDeleteEvents = hasPermission(user?.role, "events:delete");
  const canWriteEngagements = hasPermission(user?.role, "engagements:write");
  const canSubmitFeedback = hasPermission(user?.role, "engagements:feedback");
  const canIssueCert = hasPermission(user?.role, "engagements:certificate");
  const canImportRosters = hasPermission(user?.role, "rosters:import");
  const qc = useQueryClient();

  const [showCreateEvent, setShowCreateEvent] = useState(false);
  const [activeEventId, setActiveEventId] = useState<string | null>(null);
  const [selectedCollegeId, setSelectedCollegeId] = useState("");
  const [selectedEventId, setSelectedEventId] = useState("");
  const [rosterFile, setRosterFile] = useState<File | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const defaultStart = new Date(Date.now() + 3 * 86400_000).toISOString().slice(0, 16);
  const defaultEnd = new Date(Date.now() + 3 * 86400_000 + 3 * 3600_000).toISOString().slice(0, 16);
  const [eventForm, setEventForm] = useState({
    college_id: "",
    mou_id: "",
    deliverable_id: "",
    title: "",
    event_type: "workshop",
    mode: "on_campus",
    venue_or_link: "",
    start_at: defaultStart,
    end_at: defaultEnd,
    capacity: "100",
    override_blackout: false,
  });
  const [blackoutConflicts, setBlackoutConflicts] = useState<
    Array<{ label: string; window_type: string; start_date: string; end_date: string }>
  >([]);

  const [sessionForm, setSessionForm] = useState({
    title: "",
    speaker_name: "",
    track_name: "Main Track",
    session_start: defaultStart,
    session_end: defaultEnd,
  });

  const [registerStudentId, setRegisterStudentId] = useState("");
  const [feedbackDrafts, setFeedbackDrafts] = useState<Record<string, { rating: string; comment: string }>>({});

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

  const { data: collegeMous } = useQuery({
    queryKey: ["mous", "event-link", eventForm.college_id],
    enabled: canWriteEvents && showCreateEvent && Boolean(eventForm.college_id),
    queryFn: () => apiFetch<PagedResponse<MoU>>(`/mous?college_id=${eventForm.college_id}&limit=50`),
  });

  const { data: selectedMouDetail } = useQuery({
    queryKey: ["mou-detail", eventForm.mou_id],
    enabled: canWriteEvents && showCreateEvent && Boolean(eventForm.mou_id),
    queryFn: () => apiFetch<MoU>(`/mous/${eventForm.mou_id}`),
  });

  const { data: activeEventDetail } = useQuery({
    queryKey: ["event-detail", activeEventId],
    enabled: Boolean(activeEventId),
    queryFn: () => apiFetch<EventItem>(`/events/${activeEventId}`),
  });

  const { data: eventEngagements } = useQuery({
    queryKey: ["event-engagements", activeEventId],
    enabled: Boolean(activeEventId),
    queryFn: () => apiFetch<StudentEngagement[]>(`/events/${activeEventId}/engagements`),
  });

  const { data: collegeStudents } = useQuery({
    queryKey: ["students", "college", activeEventDetail?.college_id],
    enabled: Boolean(activeEventDetail?.college_id),
    queryFn: () =>
      apiFetch<PagedResponse<StudentItem>>(`/students?college_id=${activeEventDetail?.college_id}&limit=100`),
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

  const createEventMutation = useMutation({
    mutationFn: () =>
      apiFetch<EventItem>("/events", {
        method: "POST",
        body: JSON.stringify({
          college_id: eventForm.college_id,
          mou_id: eventForm.mou_id || null,
          deliverable_id: eventForm.deliverable_id || null,
          title: eventForm.title,
          event_type: eventForm.event_type,
          mode: eventForm.mode,
          venue_or_link: eventForm.venue_or_link || null,
          start_at: new Date(eventForm.start_at).toISOString(),
          end_at: new Date(eventForm.end_at).toISOString(),
          capacity: eventForm.capacity ? Number(eventForm.capacity) : null,
          override_blackout: eventForm.override_blackout,
          status: "registration_open",
        }),
      }),
    onSuccess: (created) => {
      setShowCreateEvent(false);
      setActiveEventId(created.id);
      setBlackoutConflicts([]);
      setEventForm((prev) => ({
        ...prev,
        title: "",
        venue_or_link: "",
        mou_id: "",
        deliverable_id: "",
        override_blackout: false,
      }));
      void qc.invalidateQueries({ queryKey: ["events"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        typeof err.detail === "object" &&
        err.detail !== null &&
        "conflicts" in err.detail
      ) {
        const raw = (err.detail as { conflicts?: unknown }).conflicts;
        if (Array.isArray(raw)) {
          setBlackoutConflicts(
            raw as Array<{ label: string; window_type: string; start_date: string; end_date: string }>
          );
          return;
        }
      }
      setBlackoutConflicts([]);
    },
  });

  const updateEventStatusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch<EventItem>(`/events/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["events"] });
      void qc.invalidateQueries({ queryKey: ["event-detail", activeEventId] });
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteEventMutation = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/events/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setActiveEventId(null);
      void qc.invalidateQueries({ queryKey: ["events"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const addSessionMutation = useMutation({
    mutationFn: (eventId: string) =>
      apiFetch(`/events/${eventId}/sessions`, {
        method: "POST",
        body: JSON.stringify({
          title: sessionForm.title,
          speaker_name: sessionForm.speaker_name || null,
          track_name: sessionForm.track_name || null,
          session_start: new Date(sessionForm.session_start).toISOString(),
          session_end: new Date(sessionForm.session_end).toISOString(),
        }),
      }),
    onSuccess: () => {
      setSessionForm((prev) => ({ ...prev, title: "", speaker_name: "" }));
      void qc.invalidateQueries({ queryKey: ["event-detail", activeEventId] });
    },
  });

  const registerStudentMutation = useMutation({
    mutationFn: (eventId: string) =>
      apiFetch<StudentEngagement>(`/events/${eventId}/registrations`, {
        method: "POST",
        body: JSON.stringify({ student_id: registerStudentId, submission_answers: {} }),
      }),
    onSuccess: () => {
      setRegisterStudentId("");
      void qc.invalidateQueries({ queryKey: ["event-engagements", activeEventId] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const attendanceMutation = useMutation({
    mutationFn: ({ engagementId }: { engagementId: string }) =>
      apiFetch<StudentEngagement>(`/engagements/${engagementId}/attendance`, {
        method: "PATCH",
        body: JSON.stringify({ registration_status: "attended" }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["event-engagements", activeEventId] });
    },
  });

  const feedbackMutation = useMutation({
    mutationFn: ({ engagementId, rating, comment }: { engagementId: string; rating: number; comment: string }) =>
      apiFetch<StudentEngagement>(`/engagements/${engagementId}/feedback`, {
        method: "POST",
        body: JSON.stringify({ feedback_rating: rating, feedback_comment: comment || null }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["event-engagements", activeEventId] });
      void qc.invalidateQueries({ queryKey: ["events"] });
      void qc.invalidateQueries({ queryKey: ["event-detail", activeEventId] });
    },
  });

  const issueCertMutation = useMutation({
    mutationFn: (engagementId: string) =>
      apiFetch<StudentEngagement>(`/engagements/${engagementId}/certificate`, {
        method: "POST",
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["event-engagements", activeEventId] });
    },
  });

  const uploadRosterMutation = useMutation({
    mutationFn: async () => {
      if (!selectedCollegeId || !rosterFile) {
        throw new Error("Select a college and choose a CSV or Excel roster file");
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
      const res = await apiFetch<CertificateVerification>(
        `/certificates/${encodeURIComponent(certCode.trim())}`
      );
      setCertResult(res);
    } catch {
      setCertError("Certificate code not found");
    }
  }

  const studentNameMap = new Map(
    collegeStudents?.items.map((s) => [s.id, `${s.full_name}, ${s.roll_number}`])
  );
  const activeError =
    createEventMutation.error ??
    updateEventStatusMutation.error ??
    deleteEventMutation.error ??
    addSessionMutation.error ??
    registerStudentMutation.error ??
    attendanceMutation.error ??
    feedbackMutation.error ??
    issueCertMutation.error;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Events and Batch Rosters</h1>
          <p className="mt-1 text-sm text-stone-600">
            Schedule campus workshops, track student attendance, upload rosters, and verify certificates
          </p>
        </div>
        {canWriteEvents && (
          <button
            type="button"
            onClick={() => setShowCreateEvent((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            <Plus className="h-4 w-4" />
            New Event
          </button>
        )}
      </div>

      {canWriteEvents && showCreateEvent && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createEventMutation.mutate();
          }}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <select
            required
            value={eventForm.college_id}
            onChange={(e) =>
              setEventForm({ ...eventForm, college_id: e.target.value, mou_id: "", deliverable_id: "" })
            }
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          >
            <option value="">Select host college</option>
            {collegesResp?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}, {c.code}
              </option>
            ))}
          </select>
          <select
            value={eventForm.event_type}
            onChange={(e) => setEventForm({ ...eventForm, event_type: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="workshop">Workshop</option>
            <option value="hackathon">Hackathon</option>
            <option value="webinar">Webinar</option>
            <option value="guest_lecture">Guest Lecture</option>
            <option value="fdp">FDP</option>
            <option value="recruitment_drive">Recruitment Drive</option>
          </select>
          <select
            value={eventForm.mode}
            onChange={(e) => setEventForm({ ...eventForm, mode: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="on_campus">On Campus</option>
            <option value="virtual">Virtual</option>
            <option value="hybrid">Hybrid</option>
          </select>
          <input
            required
            minLength={3}
            placeholder="Event Title"
            value={eventForm.title}
            onChange={(e) => setEventForm({ ...eventForm, title: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          />
          <input
            type="datetime-local"
            required
            value={eventForm.start_at}
            onChange={(e) => setEventForm({ ...eventForm, start_at: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            type="datetime-local"
            required
            value={eventForm.end_at}
            onChange={(e) => setEventForm({ ...eventForm, end_at: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <select
            value={eventForm.mou_id}
            onChange={(e) => setEventForm({ ...eventForm, mou_id: e.target.value, deliverable_id: "" })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="">Link an MoU if applicable</option>
            {collegeMous?.items.map((m) => (
              <option key={m.id} value={m.id}>
                {m.mou_number}
              </option>
            ))}
          </select>
          <select
            value={eventForm.deliverable_id}
            disabled={!eventForm.mou_id}
            onChange={(e) => setEventForm({ ...eventForm, deliverable_id: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm disabled:bg-stone-100 disabled:text-stone-600"
          >
            <option value="">
              {eventForm.mou_id ? "Select deliverable to credit" : "Select an MoU first"}
            </option>
            {selectedMouDetail?.deliverables?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}, {d.completed_count} of {d.target_count}
              </option>
            ))}
          </select>
          <input
            type="number"
            min={1}
            placeholder="Capacity"
            value={eventForm.capacity}
            onChange={(e) => setEventForm({ ...eventForm, capacity: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={createEventMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
          >
            {createEventMutation.isPending ? "Creating..." : "Create Event"}
          </button>

          {blackoutConflicts.length > 0 && (
            <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950 sm:col-span-4">
              <div className="font-semibold">Academic Calendar Blackout Conflict</div>
              <p>
                The chosen dates overlap with{" "}
                {blackoutConflicts
                  .map((c) => `${c.label} from ${c.start_date} to ${c.end_date}`)
                  .join(", ")}
                .
              </p>
              <label className="flex items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  checked={eventForm.override_blackout}
                  onChange={(e) => setEventForm({ ...eventForm, override_blackout: e.target.checked })}
                />
                Acknowledge and override any exam or vacation blackout conflict
              </label>
            </div>
          )}
        </form>
      )}

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {activeError instanceof ApiError ? activeError.message : "Operation failed"}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Events Directory and Event Workspace */}
        <div className="space-y-6 lg:col-span-8">
          <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-lg font-semibold text-stone-900">
                <CalendarDays className="h-4 w-4 text-teal-700" />
                Scheduled Events
              </h2>
              <span className="font-mono text-xs text-stone-600">{eventsResp?.total ?? 0} total</span>
            </div>
            <div className="divide-y divide-stone-100">
              {eventsResp?.items.map((ev) => (
                <div
                  key={ev.id}
                  onClick={() => setActiveEventId(ev.id)}
                  className={`flex cursor-pointer flex-wrap items-center justify-between gap-3 px-3 py-3.5 transition-colors duration-150 hover:bg-stone-50 ${
                    activeEventId === ev.id ? "border-l-4 border-teal-700 bg-stone-50" : ""
                  }`}
                >
                  <div>
                    <div className="font-semibold text-stone-900">{ev.title}</div>
                    <div className="text-xs text-stone-600">
                      {ev.event_type.replaceAll("_", " ")}, {ev.mode.replaceAll("_", " ")},{" "}
                      {new Date(ev.start_at).toLocaleString()}
                    </div>
                    {ev.feedback_summary?.responses ? (
                      <div className="mt-1 text-xs font-medium text-emerald-800">
                        Rated {ev.feedback_summary.avg_rating} out of 5 with NPS {ev.feedback_summary.nps} from{" "}
                        {ev.feedback_summary.responses} responses
                      </div>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <StatusPill value={ev.status} />
                    {canWriteEvents && ev.status !== "completed" && ev.status !== "cancelled" && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          updateEventStatusMutation.mutate({ id: ev.id, status: "completed" });
                        }}
                        className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        Mark completed
                      </button>
                    )}
                    {canDeleteEvents && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (window.confirm(`Delete event "${ev.title}"?`)) {
                            deleteEventMutation.mutate(ev.id);
                          }
                        }}
                        className="text-xs font-medium text-rose-700 underline-offset-4 hover:underline"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {activeEventDetail && (
            <div className="space-y-5 rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 pb-3">
                <div>
                  <h3 className="text-base font-bold text-stone-900">{activeEventDetail.title}</h3>
                  <p className="text-xs text-stone-600">
                    {activeEventDetail.sessions?.length ?? 0} sessions and {eventEngagements?.length ?? 0}{" "}
                    registered students
                  </p>
                </div>
                <StatusPill value={activeEventDetail.status} />
              </div>

              {/* Sessions */}
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-stone-600">
                  Track Sessions
                </h4>
                <div className="space-y-1.5 text-xs">
                  {activeEventDetail.sessions?.map((s) => (
                    <div key={s.id} className="flex items-center justify-between rounded bg-stone-50 px-3 py-2">
                      <div>
                        <span className="font-semibold text-stone-900">{s.title}</span>
                        {s.speaker_name && <span className="text-stone-600"> by {s.speaker_name}</span>}
                      </div>
                      <span className="font-mono text-stone-600">
                        {new Date(s.session_start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </span>
                    </div>
                  ))}
                  {!activeEventDetail.sessions?.length && (
                    <p className="text-xs text-stone-600">No sessions scheduled yet.</p>
                  )}
                </div>

                {canWriteEvents && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      addSessionMutation.mutate(activeEventDetail.id);
                    }}
                    className="mt-2 grid gap-2 sm:grid-cols-4"
                  >
                    <input
                      required
                      placeholder="Session title"
                      value={sessionForm.title}
                      onChange={(e) => setSessionForm({ ...sessionForm, title: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs sm:col-span-2"
                    />
                    <input
                      placeholder="Speaker"
                      value={sessionForm.speaker_name}
                      onChange={(e) => setSessionForm({ ...sessionForm, speaker_name: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                    >
                      Add session
                    </button>
                  </form>
                )}
              </div>

              {/* Student Engagements */}
              <div>
                <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-stone-600">
                  <Users className="h-3.5 w-3.5 text-teal-700" />
                  Student Engagements and Certificates
                </h4>

                {canWriteEngagements && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (registerStudentId) registerStudentMutation.mutate(activeEventDetail.id);
                    }}
                    className="mb-3 flex gap-2"
                  >
                    <select
                      required
                      value={registerStudentId}
                      onChange={(e) => setRegisterStudentId(e.target.value)}
                      className="flex-1 rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                    >
                      <option value="">Select student from host college</option>
                      {collegeStudents?.items.map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.full_name}, {st.roll_number}
                        </option>
                      ))}
                    </select>
                    <button
                      type="submit"
                      disabled={registerStudentMutation.isPending}
                      className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                    >
                      Register Student
                    </button>
                  </form>
                )}

                <div className="space-y-2">
                  {eventEngagements?.map((eng) => {
                    const draft = feedbackDrafts[eng.id] ?? {
                      rating: String(eng.feedback_rating ?? 5),
                      comment: eng.feedback_comment ?? "",
                    };
                    return (
                      <div key={eng.id} className="rounded-lg border border-stone-100 bg-stone-50 p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="font-semibold text-stone-900">
                              {studentNameMap.get(eng.student_id) ?? eng.student_id}
                            </span>
                            {eng.certificate_code && (
                              <span className="ml-2 font-mono text-emerald-800">{eng.certificate_code}</span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-3">
                            <StatusPill value={eng.registration_status} />
                            {canWriteEngagements && eng.registration_status === "registered" && (
                              <button
                                type="button"
                                onClick={() => attendanceMutation.mutate({ engagementId: eng.id })}
                                className="text-[11px] font-semibold text-teal-800 underline-offset-4 hover:underline"
                              >
                                Mark attended
                              </button>
                            )}
                            {canIssueCert && eng.registration_status === "attended" && !eng.certificate_code && (
                              <button
                                type="button"
                                onClick={() => issueCertMutation.mutate(eng.id)}
                                className="text-[11px] font-semibold text-emerald-800 underline-offset-4 hover:underline"
                              >
                                Issue certificate
                              </button>
                            )}
                          </div>
                        </div>

                        {canSubmitFeedback && (
                          <form
                            onSubmit={(e) => {
                              e.preventDefault();
                              feedbackMutation.mutate({
                                engagementId: eng.id,
                                rating: Number(draft.rating),
                                comment: draft.comment,
                              });
                            }}
                            className="mt-2 flex flex-wrap items-center gap-2"
                          >
                            <select
                              value={draft.rating}
                              onChange={(e) =>
                                setFeedbackDrafts({
                                  ...feedbackDrafts,
                                  [eng.id]: { ...draft, rating: e.target.value },
                                })
                              }
                              className="rounded border border-stone-300 bg-white px-2 py-1 text-[11px]"
                            >
                              <option value="5">5 stars</option>
                              <option value="4">4 stars</option>
                              <option value="3">3 stars</option>
                              <option value="2">2 stars</option>
                              <option value="1">1 star</option>
                            </select>
                            <input
                              placeholder="Feedback comment"
                              value={draft.comment}
                              onChange={(e) =>
                                setFeedbackDrafts({
                                  ...feedbackDrafts,
                                  [eng.id]: { ...draft, comment: e.target.value },
                                })
                              }
                              className="min-w-0 flex-1 rounded border border-stone-300 bg-white px-2 py-1 text-[11px]"
                            />
                            <button
                              type="submit"
                              className="text-[11px] font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                            >
                              Save feedback
                            </button>
                          </form>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Batch Roster Uploader and Certificate Verifier */}
        <div className="space-y-6 lg:col-span-4">
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-2xs">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold text-stone-900">
              <FileSpreadsheet className="h-4 w-4 text-teal-700" />
              Bulk Student Roster Upload
            </h2>
            {canImportRosters ? (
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
                  <option value="">Select partner college</option>
                  {collegesResp?.items.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}, {c.code}
                    </option>
                  ))}
                </select>

                <select
                  value={selectedEventId}
                  onChange={(e) => setSelectedEventId(e.target.value)}
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-xs"
                >
                  <option value="">Auto-enroll in event if needed</option>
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
                  className="flex w-full items-center justify-center gap-2 rounded-lg bg-teal-700 py-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
                >
                  <UploadCloud className="h-4 w-4" />
                  {uploadRosterMutation.isPending ? "Uploading Roster..." : "Upload CSV or Excel"}
                </button>
              </form>
            ) : (
              <p className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2.5 text-xs text-stone-700">
                Coordinator, Partnership Manager, or Admin access is required to upload student rosters.
              </p>
            )}

            {uploadRosterMutation.error && (
              <div className="mt-3 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {uploadRosterMutation.error instanceof ApiError
                  ? uploadRosterMutation.error.message
                  : uploadRosterMutation.error.message}
              </div>
            )}

            {activeJob && (
              <div className="mt-4 space-y-2 rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Import Status</span>
                  <StatusPill value={activeJob.status} />
                </div>
                <div className="font-mono text-stone-700">
                  {activeJob.total_rows} rows processed, {activeJob.success_rows} succeeded, {activeJob.failed_rows}{" "}
                  failed
                </div>
                {activeJob.error_report.length > 0 && (
                  <ul className="max-h-28 space-y-1 overflow-y-auto text-[11px] text-rose-800">
                    {activeJob.error_report.map((err) => (
                      <li key={`${err.row}-${err.reason}`}>
                        Row {err.row} failed because {err.reason}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          {/* Certificate Verification */}
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-2xs">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold text-stone-900">
              <Award className="h-4 w-4 text-teal-700" />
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
                className="rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white transition-colors duration-150 hover:bg-stone-800"
              >
                Verify
              </button>
            </form>
            {certResult && (
              <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
                <div className="font-bold">{certResult.student_name}</div>
                <div>{certResult.college_name}</div>
                <div className="text-emerald-900">{certResult.event_title}</div>
                <div className="mt-1 font-mono text-[11px]">Issued {certResult.certificate_code}</div>
              </div>
            )}
            {certError && <div className="mt-2 text-xs text-rose-800">{certError}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
