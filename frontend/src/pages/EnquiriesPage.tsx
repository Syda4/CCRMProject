import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { useUndo } from "../context/UndoContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { College, Enquiry, FollowUpActivity, PagedResponse } from "../types/api";

const KANBAN_COLUMNS = ["new", "qualified", "proposal_sent", "converted", "lost"] as const;

export function EnquiriesPage() {
  const { user } = useAuth();
  const { showUndo } = useUndo();
  const canWriteEnquiries = hasPermission(user?.role, "enquiries:write");
  const canCloseEnquiry = hasPermission(user?.role, "enquiries:close");
  const canConvertMou = hasPermission(user?.role, "enquiries:convert_mou");
  const canConvertEvent = hasPermission(user?.role, "enquiries:convert_event");
  const canDeleteEnquiries = hasPermission(user?.role, "enquiries:delete");
  const canWriteActivities = hasPermission(user?.role, "activities:write");
  const canDeleteActivities = hasPermission(user?.role, "activities:delete");
  const qc = useQueryClient();

  const [showNewEnquiry, setShowNewEnquiry] = useState(false);
  const [showNewActivity, setShowNewActivity] = useState(false);
  const [convertModal, setConvertModal] = useState<{
    mode: "mou" | "event";
    enquiry: Enquiry;
  } | null>(null);

  const [enquiryForm, setEnquiryForm] = useState({
    college_id: "",
    source: "website",
    enquiry_type: "workshop_request",
    priority: "medium",
    ball_in_court: "corporate",
    subject: "",
    description: "",
  });

  const [activityForm, setActivityForm] = useState({
    college_id: "",
    enquiry_id: "",
    activity_type: "call",
    subject: "",
    notes: "",
    next_follow_up_at: "",
  });

  const todayStr = new Date().toISOString().slice(0, 10);
  const nextYearDate = new Date();
  nextYearDate.setFullYear(nextYearDate.getFullYear() + 1);
  const nextYearStr = nextYearDate.toISOString().slice(0, 10);

  const [convertMouForm, setConvertMouForm] = useState({
    college_id: "",
    mou_number: `CCRM-MOU-${Date.now().toString().slice(-5)}`,
    mou_type: "training",
    effective_date: todayStr,
    expiry_date: nextYearStr,
  });

  const defaultStart = new Date(Date.now() + 7 * 86400_000).toISOString().slice(0, 16);
  const defaultEnd = new Date(Date.now() + 7 * 86400_000 + 3 * 3600_000).toISOString().slice(0, 16);
  const [convertEventForm, setConvertEventForm] = useState({
    college_id: "",
    event_type: "workshop",
    mode: "on_campus",
    start_at: defaultStart,
    end_at: defaultEnd,
    capacity: "100",
  });

  const { data: collegesResp } = useQuery({
    queryKey: ["colleges", "dropdown"],
    enabled: canWriteEnquiries || canWriteActivities,
    queryFn: () => apiFetch<PagedResponse<College>>("/colleges?limit=100"),
  });

  const { data: enquiriesResp } = useQuery({
    queryKey: ["enquiries"],
    queryFn: () => apiFetch<PagedResponse<Enquiry>>("/enquiries?limit=50"),
  });

  const { data: activitiesResp } = useQuery({
    queryKey: ["activities"],
    queryFn: () => apiFetch<PagedResponse<FollowUpActivity>>("/activities?limit=30"),
  });

  const createEnquiryMutation = useMutation({
    mutationFn: () =>
      apiFetch<Enquiry>("/enquiries", {
        method: "POST",
        body: JSON.stringify({
          college_id: enquiryForm.college_id || null,
          source: enquiryForm.source,
          enquiry_type: enquiryForm.enquiry_type,
          priority: enquiryForm.priority,
          ball_in_court: enquiryForm.ball_in_court,
          subject: enquiryForm.subject,
          description: enquiryForm.description,
        }),
      }),
    onSuccess: () => {
      setShowNewEnquiry(false);
      setEnquiryForm({
        college_id: "",
        source: "website",
        enquiry_type: "workshop_request",
        priority: "medium",
        ball_in_court: "corporate",
        subject: "",
        description: "",
      });
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const moveStageMutation = useMutation({
    mutationFn: ({
      id,
      version,
      status,
      ball_in_court,
    }: {
      id: string;
      version: number;
      status?: string;
      ball_in_court?: string;
    }) =>
      apiFetch<Enquiry>(`/enquiries/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ version, status, ball_in_court }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteEnquiryMutation = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/enquiries/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const convertMouMutation = useMutation({
    mutationFn: (enq: Enquiry) =>
      apiFetch<Enquiry>(`/enquiries/${enq.id}/convert-to-mou`, {
        method: "POST",
        body: JSON.stringify({
          version: enq.version,
          college_id: convertMouForm.college_id || enq.college_id,
          mou_number: convertMouForm.mou_number,
          mou_type: convertMouForm.mou_type,
          effective_date: convertMouForm.effective_date,
          expiry_date: convertMouForm.expiry_date,
        }),
      }),
    onSuccess: () => {
      setConvertModal(null);
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const convertEventMutation = useMutation({
    mutationFn: (enq: Enquiry) =>
      apiFetch<Enquiry>(`/enquiries/${enq.id}/convert-to-event`, {
        method: "POST",
        body: JSON.stringify({
          version: enq.version,
          college_id: convertEventForm.college_id || enq.college_id,
          event_type: convertEventForm.event_type,
          mode: convertEventForm.mode,
          start_at: new Date(convertEventForm.start_at).toISOString(),
          end_at: new Date(convertEventForm.end_at).toISOString(),
          capacity: convertEventForm.capacity ? Number(convertEventForm.capacity) : null,
        }),
      }),
    onSuccess: () => {
      setConvertModal(null);
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["events"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const createActivityMutation = useMutation({
    mutationFn: () =>
      apiFetch<FollowUpActivity>("/activities", {
        method: "POST",
        body: JSON.stringify({
          college_id: activityForm.college_id,
          enquiry_id: activityForm.enquiry_id || null,
          activity_type: activityForm.activity_type,
          subject: activityForm.subject,
          notes: activityForm.notes || null,
          next_follow_up_at: activityForm.next_follow_up_at
            ? new Date(activityForm.next_follow_up_at).toISOString()
            : null,
        }),
      }),
    onSuccess: () => {
      setShowNewActivity(false);
      setActivityForm({
        college_id: "",
        enquiry_id: "",
        activity_type: "call",
        subject: "",
        notes: "",
        next_follow_up_at: "",
      });
      void qc.invalidateQueries({ queryKey: ["activities"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const completeActivityMutation = useMutation({
    mutationFn: (activityId: string) =>
      apiFetch<FollowUpActivity>(`/activities/${activityId}/complete`, {
        method: "PATCH",
        body: JSON.stringify({ outcome: "positive" }),
      }),
    onMutate: async (activityId) => {
      await qc.cancelQueries({ queryKey: ["activities"] });
      const prev = qc.getQueryData<PagedResponse<FollowUpActivity>>(["activities"]);
      if (prev) {
        qc.setQueryData<PagedResponse<FollowUpActivity>>(["activities"], {
          ...prev,
          items: prev.items.map((a) =>
            a.id === activityId ? { ...a, status: "completed", outcome: "positive" } : a
          ),
        });
      }
      return { prev };
    },
    onError: (_err, _id, ctx) => {
      if (ctx?.prev) qc.setQueryData(["activities"], ctx.prev);
    },
    onSuccess: (completed) => {
      void qc.invalidateQueries({ queryKey: ["activities"] });
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      showUndo(
        completed.pulse_refreshed
          ? "Activity completed and college pulse refreshed"
          : "Follow-up activity completed",
        async () => {
          await apiFetch(`/activities/${completed.id}/reopen`, {
            method: "POST",
            body: JSON.stringify({
              previous_college_touch_at: completed.previous_college_touch_at ?? null,
            }),
          });
          void qc.invalidateQueries({ queryKey: ["activities"] });
          void qc.invalidateQueries({ queryKey: ["colleges"] });
          void qc.invalidateQueries({ queryKey: ["dashboard"] });
        }
      );
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["activities"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteActivityMutation = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/activities/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["activities"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const enquiries = enquiriesResp?.items ?? [];
  const activeError =
    createEnquiryMutation.error ??
    moveStageMutation.error ??
    deleteEnquiryMutation.error ??
    convertMouMutation.error ??
    convertEventMutation.error ??
    createActivityMutation.error ??
    completeActivityMutation.error ??
    deleteActivityMutation.error;

  function openConvertModal(mode: "mou" | "event", enquiry: Enquiry) {
    setConvertMouForm((prev) => ({
      ...prev,
      college_id: enquiry.college_id ?? "",
      mou_number: `CCRM-MOU-${Date.now().toString().slice(-5)}`,
    }));
    setConvertEventForm((prev) => ({
      ...prev,
      college_id: enquiry.college_id ?? "",
    }));
    setConvertModal({ mode, enquiry });
  }

  function handleCreateEnquiry(e: FormEvent) {
    e.preventDefault();
    createEnquiryMutation.mutate();
  }

  function handleCreateActivity(e: FormEvent) {
    e.preventDefault();
    createActivityMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Enquiries and Follow-Ups</h1>
          <p className="mt-1 text-sm text-stone-600">
            Track incoming campus requests, qualify active leads, and manage scheduled follow-ups
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-5">
          {canWriteActivities && (
            <button
              type="button"
              onClick={() => setShowNewActivity((v) => !v)}
              className="text-sm font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
            >
              Schedule follow-up
            </button>
          )}
          {canWriteEnquiries && (
            <button
              type="button"
              onClick={() => setShowNewEnquiry((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
            >
              <Plus className="h-4 w-4" />
              New Enquiry
            </button>
          )}
        </div>
      </div>

      {canWriteEnquiries && showNewEnquiry && (
        <form
          onSubmit={handleCreateEnquiry}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <select
            value={enquiryForm.college_id}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, college_id: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          >
            <option value="">General inbound lead</option>
            {collegesResp?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}, {c.code}
              </option>
            ))}
          </select>
          <select
            value={enquiryForm.source}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, source: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="website">Website</option>
            <option value="referral">Referral</option>
            <option value="event">Event</option>
            <option value="cold_outreach">Cold Outreach</option>
            <option value="inbound_email">Inbound Email</option>
          </select>
          <select
            value={enquiryForm.enquiry_type}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, enquiry_type: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="workshop_request">Workshop Request</option>
            <option value="new_partnership">New Partnership</option>
            <option value="campus_hiring">Campus Hiring</option>
            <option value="mou_inquiry">MoU Inquiry</option>
          </select>
          <input
            required
            minLength={3}
            placeholder="Enquiry subject"
            value={enquiryForm.subject}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, subject: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-3"
          />
          <select
            value={enquiryForm.priority}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, priority: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="low">Low Priority</option>
            <option value="medium">Medium Priority</option>
            <option value="high">High Priority</option>
            <option value="urgent">Urgent</option>
          </select>
          <textarea
            required
            minLength={3}
            rows={2}
            placeholder="Requirements, preferred dates, or background notes"
            value={enquiryForm.description}
            onChange={(e) => setEnquiryForm({ ...enquiryForm, description: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-3"
          />
          <button
            type="submit"
            disabled={createEnquiryMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
          >
            {createEnquiryMutation.isPending ? "Saving..." : "Create Enquiry"}
          </button>
        </form>
      )}

      {canWriteActivities && showNewActivity && (
        <form
          onSubmit={handleCreateActivity}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <select
            required
            value={activityForm.college_id}
            onChange={(e) => setActivityForm({ ...activityForm, college_id: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          >
            <option value="">Select partner college</option>
            {collegesResp?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}, {c.code}
              </option>
            ))}
          </select>
          <select
            value={activityForm.activity_type}
            onChange={(e) => setActivityForm({ ...activityForm, activity_type: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="call">Call</option>
            <option value="email">Email</option>
            <option value="meeting">Meeting</option>
            <option value="campus_visit">Campus Visit</option>
            <option value="demo">Demo</option>
            <option value="note">Note</option>
          </select>
          <input
            type="datetime-local"
            value={activityForm.next_follow_up_at}
            onChange={(e) => setActivityForm({ ...activityForm, next_follow_up_at: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            minLength={2}
            placeholder="Follow-up subject"
            value={activityForm.subject}
            onChange={(e) => setActivityForm({ ...activityForm, subject: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-3"
          />
          <button
            type="submit"
            disabled={createActivityMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
          >
            {createActivityMutation.isPending ? "Saving..." : "Save Follow-Up"}
          </button>
        </form>
      )}

      {convertModal && (
        <div className="rounded-xl border border-stone-300 bg-white p-5 shadow-2xs">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-bold text-stone-900">
              {convertModal.mode === "mou" ? "Convert Enquiry to MoU" : "Convert Enquiry to Event"} for{" "}
              {convertModal.enquiry.subject}
            </h2>
            <button
              type="button"
              onClick={() => setConvertModal(null)}
              className="text-xs font-medium text-stone-600 underline-offset-4 hover:text-stone-950 hover:underline"
            >
              Cancel
            </button>
          </div>

          {convertModal.mode === "mou" ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                convertMouMutation.mutate(convertModal.enquiry);
              }}
              className="grid gap-3 sm:grid-cols-5"
            >
              <select
                required
                value={convertMouForm.college_id}
                onChange={(e) => setConvertMouForm({ ...convertMouForm, college_id: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              >
                <option value="">Select college</option>
                {collegesResp?.items.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}, {c.code}
                  </option>
                ))}
              </select>
              <input
                required
                placeholder="MoU Number"
                value={convertMouForm.mou_number}
                onChange={(e) => setConvertMouForm({ ...convertMouForm, mou_number: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              />
              <input
                type="date"
                required
                value={convertMouForm.effective_date}
                onChange={(e) => setConvertMouForm({ ...convertMouForm, effective_date: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              />
              <input
                type="date"
                required
                value={convertMouForm.expiry_date}
                onChange={(e) => setConvertMouForm({ ...convertMouForm, expiry_date: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={convertMouMutation.isPending}
                className="rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white hover:bg-teal-800"
              >
                {convertMouMutation.isPending ? "Converting..." : "Create Draft MoU"}
              </button>
            </form>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                convertEventMutation.mutate(convertModal.enquiry);
              }}
              className="grid gap-3 sm:grid-cols-5"
            >
              <select
                required
                value={convertEventForm.college_id}
                onChange={(e) => setConvertEventForm({ ...convertEventForm, college_id: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              >
                <option value="">Select college</option>
                {collegesResp?.items.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}, {c.code}
                  </option>
                ))}
              </select>
              <select
                value={convertEventForm.event_type}
                onChange={(e) => setConvertEventForm({ ...convertEventForm, event_type: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              >
                <option value="workshop">Workshop</option>
                <option value="hackathon">Hackathon</option>
                <option value="webinar">Webinar</option>
                <option value="guest_lecture">Guest Lecture</option>
                <option value="fdp">FDP</option>
                <option value="recruitment_drive">Recruitment Drive</option>
              </select>
              <input
                type="datetime-local"
                required
                value={convertEventForm.start_at}
                onChange={(e) => setConvertEventForm({ ...convertEventForm, start_at: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              />
              <input
                type="datetime-local"
                required
                value={convertEventForm.end_at}
                onChange={(e) => setConvertEventForm({ ...convertEventForm, end_at: e.target.value })}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={convertEventMutation.isPending}
                className="rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white hover:bg-teal-800"
              >
                {convertEventMutation.isPending ? "Converting..." : "Create Event"}
              </button>
            </form>
          )}
        </div>
      )}

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {activeError instanceof ApiError ? activeError.message : "Operation failed"}
        </div>
      )}

      {/* Pipeline Stages */}
      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-5">
        {KANBAN_COLUMNS.map((col) => {
          const cards = enquiries.filter((e) => e.status === col);
          return (
            <div key={col} className="flex flex-col rounded-xl border border-stone-200 bg-stone-100/80 p-3">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-stone-800">
                  {col.replaceAll("_", " ")}
                </span>
                <span className="rounded-full bg-white px-2 py-0.5 font-mono text-xs font-semibold text-stone-700">
                  {cards.length}
                </span>
              </div>
              <div className="space-y-2.5">
                {cards.map((card) => (
                  <div key={card.id} className="rounded-lg border border-stone-200 bg-white p-3.5 shadow-2xs">
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <StatusPill value={card.priority} />
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-stone-600">v{card.version}</span>
                        {canDeleteEnquiries && (
                          <button
                            type="button"
                            onClick={() => {
                              if (window.confirm(`Delete enquiry "${card.subject}"?`)) {
                                deleteEnquiryMutation.mutate(card.id);
                              }
                            }}
                            className="text-[11px] font-medium text-rose-700 underline-offset-4 hover:underline"
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="text-sm font-semibold text-stone-900">{card.subject}</div>
                    <div className="mt-1 line-clamp-2 text-xs text-stone-600">{card.description}</div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-stone-600">
                      <StatusPill value={String(card.custom_fields?.ball_in_court || "corporate")} />
                      <span className="font-mono">
                        Corp {Number(card.custom_fields?.corporate_wait_days ?? 0)}d
                      </span>
                      <span className="font-mono">
                        College {Number(card.custom_fields?.college_wait_days ?? 0)}d
                      </span>
                    </div>
                    {col !== "converted" && col !== "lost" && (
                      <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-stone-100 pt-2">
                        {canWriteEnquiries && (
                          <button
                            type="button"
                            onClick={() => {
                              const currBic = String(card.custom_fields?.ball_in_court || "corporate");
                              moveStageMutation.mutate({
                                id: card.id,
                                version: card.version,
                                ball_in_court: currBic === "corporate" ? "college" : "corporate",
                              });
                            }}
                            className="text-[11px] font-medium text-stone-700 underline-offset-4 hover:underline"
                          >
                            {String(card.custom_fields?.ball_in_court || "corporate") === "corporate"
                              ? "Pass to college"
                              : "Pull to corporate"}
                          </button>
                        )}
                        {canWriteEnquiries && col === "new" && (
                          <button
                            type="button"
                            onClick={() =>
                              moveStageMutation.mutate({ id: card.id, version: card.version, status: "qualified" })
                            }
                            className="text-[11px] font-semibold text-teal-800 underline-offset-4 hover:underline"
                          >
                            Qualify
                          </button>
                        )}
                        {canWriteEnquiries && col === "qualified" && (
                          <button
                            type="button"
                            onClick={() =>
                              moveStageMutation.mutate({
                                id: card.id,
                                version: card.version,
                                status: "proposal_sent",
                              })
                            }
                            className="text-[11px] font-semibold text-teal-800 underline-offset-4 hover:underline"
                          >
                            Send proposal
                          </button>
                        )}
                        {canConvertEvent && (col === "qualified" || col === "proposal_sent") && (
                          <button
                            type="button"
                            onClick={() => openConvertModal("event", card)}
                            className="text-[11px] font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                          >
                            To event
                          </button>
                        )}
                        {canConvertMou && (col === "qualified" || col === "proposal_sent") && (
                          <button
                            type="button"
                            onClick={() => openConvertModal("mou", card)}
                            className="text-[11px] font-semibold text-teal-800 underline-offset-4 hover:underline"
                          >
                            To MoU
                          </button>
                        )}
                        {canCloseEnquiry && (
                          <button
                            type="button"
                            onClick={() =>
                              moveStageMutation.mutate({ id: card.id, version: card.version, status: "lost" })
                            }
                            className="text-[11px] text-stone-600 underline-offset-4 hover:text-stone-900 hover:underline"
                          >
                            Mark lost
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* Follow-Up Activities */}
      <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-stone-900">
            <Clock className="h-4 w-4 text-teal-700" />
            Follow-Up Activity Queue
          </h2>
          <span className="font-mono text-xs text-stone-600">{activitiesResp?.total ?? 0} total</span>
        </div>
        <div className="divide-y divide-stone-100">
          {activitiesResp?.items.map((act) => (
            <div key={act.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <div className="text-sm font-medium text-stone-900">{act.subject}</div>
                <div className="text-xs text-stone-600">
                  {act.activity_type.replaceAll("_", " ")}{" "}
                  {act.next_follow_up_at
                    ? `scheduled for ${new Date(act.next_follow_up_at).toLocaleString()}`
                    : "without follow-up date"}
                </div>
              </div>
              <div className="flex items-center gap-3">
                <StatusPill value={act.status} />
                {canWriteActivities && act.status !== "completed" && (
                  <button
                    type="button"
                    onClick={() => completeActivityMutation.mutate(act.id)}
                    className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                  >
                    Complete
                  </button>
                )}
                {canDeleteActivities && (
                  <button
                    type="button"
                    onClick={() => {
                      if (window.confirm(`Delete follow-up "${act.subject}"?`)) {
                        deleteActivityMutation.mutate(act.id);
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
    </div>
  );
}
