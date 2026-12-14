import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap, Plus, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { College, PagedResponse, StudentItem } from "../types/api";

export function StudentsPage() {
  const { user } = useAuth();
  const canWriteStudents = hasPermission(user?.role, "students:write");
  const canDeleteStudents = hasPermission(user?.role, "students:delete");
  const qc = useQueryClient();

  const [search, setSearch] = useState("");
  const [collegeFilter, setCollegeFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);

  const [form, setForm] = useState({
    college_id: "",
    roll_number: "",
    full_name: "",
    email: "",
    graduation_year: "2027",
    cgpa: "8.5",
    skills: "Python, FastAPI",
  });

  const [editForm, setEditForm] = useState({
    full_name: "",
    graduation_year: "2027",
    cgpa: "",
    skills: "",
  });

  const { data: collegesResp } = useQuery({
    queryKey: ["colleges", "dropdown"],
    queryFn: () => apiFetch<PagedResponse<College>>("/colleges?limit=100"),
  });

  const { data: studentsResp, isLoading } = useQuery({
    queryKey: ["students", search, collegeFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search.trim()) params.set("q", search.trim());
      if (collegeFilter) params.set("college_id", collegeFilter);
      params.set("limit", "50");
      return apiFetch<PagedResponse<StudentItem>>(`/students?${params.toString()}`);
    },
  });

  const createStudentMutation = useMutation({
    mutationFn: () =>
      apiFetch<StudentItem>("/students", {
        method: "POST",
        body: JSON.stringify({
          college_id: form.college_id,
          roll_number: form.roll_number,
          full_name: form.full_name,
          email: form.email,
          graduation_year: Number(form.graduation_year),
          cgpa: form.cgpa ? Number(form.cgpa) : null,
          skills: form.skills
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setForm((prev) => ({ ...prev, roll_number: "", full_name: "", email: "" }));
      void qc.invalidateQueries({ queryKey: ["students"] });
    },
  });

  const updateStudentMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<StudentItem>(`/students/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          full_name: editForm.full_name,
          graduation_year: Number(editForm.graduation_year),
          cgpa: editForm.cgpa ? Number(editForm.cgpa) : null,
          skills: editForm.skills
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      }),
    onSuccess: () => {
      setEditingId(null);
      void qc.invalidateQueries({ queryKey: ["students"] });
    },
  });

  const deleteStudentMutation = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/students/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["students"] });
    },
  });

  const collegeMap = new Map(collegesResp?.items.map((c) => [c.id, `${c.name}, ${c.code}`]));
  const activeError =
    createStudentMutation.error ?? updateStudentMutation.error ?? deleteStudentMutation.error;

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    createStudentMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Student Directory</h1>
          <p className="mt-1 text-sm text-stone-600">
            Academic profiles, graduation cohorts, and technical skills across partner campuses
          </p>
        </div>
        {canWriteStudents && (
          <button
            type="button"
            onClick={() => setShowCreate((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            <Plus className="h-4 w-4" />
            Add Student
          </button>
        )}
      </div>

      {canWriteStudents && showCreate && (
        <form
          onSubmit={handleCreate}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <select
            required
            value={form.college_id}
            onChange={(e) => setForm({ ...form, college_id: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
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
            placeholder="Roll Number"
            value={form.roll_number}
            onChange={(e) => setForm({ ...form, roll_number: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            type="number"
            required
            min={2000}
            max={2100}
            placeholder="Graduation Year"
            value={form.graduation_year}
            onChange={(e) => setForm({ ...form, graduation_year: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            placeholder="Full Name"
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            type="email"
            placeholder="Email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            placeholder="Comma-separated skills"
            value={form.skills}
            onChange={(e) => setForm({ ...form, skills: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={createStudentMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            {createStudentMutation.isPending ? "Saving..." : "Save Student"}
          </button>
        </form>
      )}

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {activeError instanceof ApiError ? activeError.message : "Operation failed"}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-stone-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, roll number, or email"
            className="w-full rounded-lg border border-stone-300 bg-white py-2 pl-9 pr-3 text-sm"
          />
        </div>
        <select
          value={collegeFilter}
          onChange={(e) => setCollegeFilter(e.target.value)}
          className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Colleges</option>
          {collegesResp?.items.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}, {c.code}
            </option>
          ))}
        </select>
      </div>

      <div className="rounded-2xl border border-stone-200 bg-white shadow-2xs">
        <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
          <span className="flex items-center gap-2">
            <GraduationCap className="h-4 w-4 text-teal-700" />
            Enrolled Profiles
          </span>
          <span className="font-mono">{studentsResp?.total ?? 0} total</span>
        </div>
        {isLoading ? (
          <div className="p-4 text-sm text-stone-600">Loading students...</div>
        ) : (
          <div className="divide-y divide-stone-100">
            {studentsResp?.items.map((st) => (
              <div key={st.id} className="px-4 py-3.5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold text-stone-900">
                      {st.full_name}{" "}
                      <span className="font-mono text-xs font-normal text-stone-600">{st.roll_number}</span>
                    </div>
                    <div className="text-xs text-stone-600">
                      {st.email}, {collegeMap.get(st.college_id) ?? st.college_id}, Class of {st.graduation_year}
                      {st.cgpa !== null && `, CGPA ${st.cgpa}`}
                    </div>
                    {st.skills.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {st.skills.map((sk) => (
                          <span key={sk} className="rounded bg-stone-100 px-2 py-0.5 text-[11px] text-stone-800">
                            {sk}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-4">
                    {canWriteStudents && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(editingId === st.id ? null : st.id);
                          setEditForm({
                            full_name: st.full_name,
                            graduation_year: String(st.graduation_year),
                            cgpa: st.cgpa !== null ? String(st.cgpa) : "",
                            skills: st.skills.join(", "),
                          });
                        }}
                        className="text-xs font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                      >
                        {editingId === st.id ? "Close" : "Edit"}
                      </button>
                    )}
                    {canDeleteStudents && (
                      <button
                        type="button"
                        onClick={() => {
                          if (window.confirm(`Delete student ${st.full_name}?`)) {
                            deleteStudentMutation.mutate(st.id);
                          }
                        }}
                        className="text-xs font-medium text-rose-700 underline-offset-4 hover:underline"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>

                {canWriteStudents && editingId === st.id && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      updateStudentMutation.mutate(st.id);
                    }}
                    className="mt-3 grid gap-2 rounded-lg border border-stone-200 bg-stone-50 p-3 sm:grid-cols-5"
                  >
                    <input
                      required
                      value={editForm.full_name}
                      onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })}
                      className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      required
                      value={editForm.graduation_year}
                      onChange={(e) => setEditForm({ ...editForm, graduation_year: e.target.value })}
                      className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      placeholder="CGPA"
                      value={editForm.cgpa}
                      onChange={(e) => setEditForm({ ...editForm, cgpa: e.target.value })}
                      className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      placeholder="Comma-separated skills"
                      value={editForm.skills}
                      onChange={(e) => setEditForm({ ...editForm, skills: e.target.value })}
                      className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                    >
                      Save
                    </button>
                  </form>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
