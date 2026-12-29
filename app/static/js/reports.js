/**
 * Reports page: filter by date range, subject, and roll number;
 * view student-wise percentages and daily log; delete wrong entries; export CSV.
 */

const filterForm = document.getElementById("filterForm");
const clearFiltersBtn = document.getElementById("clearFiltersBtn");
const exportCsvBtn = document.getElementById("exportCsvBtn");
const startDateInput = document.getElementById("startDate");
const endDateInput = document.getElementById("endDate");
const subjectFilter = document.getElementById("subjectFilter");
const rollFilter = document.getElementById("rollFilter");

const totalClassesBadge = document.getElementById("totalClassesBadge");
const summaryTableBody = document.getElementById("summaryTableBody");
const dailyLogBody = document.getElementById("dailyLogBody");
const logCount = document.getElementById("logCount");

function buildQueryParams() {
  const params = new URLSearchParams();
  if (startDateInput.value) params.set("start_date", startDateInput.value);
  if (endDateInput.value) params.set("end_date", endDateInput.value);
  if (subjectFilter.value) params.set("subject", subjectFilter.value);
  if (rollFilter.value.trim()) params.set("roll_no", rollFilter.value.trim());
  return params.toString();
}

function renderSummary(summary) {
  if (!summary.length) {
    summaryTableBody.innerHTML = `
      <tr><td colspan="6" class="px-6 py-8 text-center text-slate-400">No students match the current filter.</td></tr>`;
    return;
  }
  summaryTableBody.innerHTML = summary
    .map((row) => {
      const pctColor =
        row.percentage >= 75
          ? "text-emerald-700 bg-emerald-50"
          : row.percentage >= 50
          ? "text-amber-700 bg-amber-50"
          : "text-rose-700 bg-rose-50";
      return `
        <tr class="hover:bg-slate-50">
          <td class="px-6 py-3 font-medium text-slate-900">${escapeHtml(row.roll_no)}</td>
          <td class="px-6 py-3 text-slate-700">${escapeHtml(row.name)}</td>
          <td class="px-6 py-3 text-slate-600">${escapeHtml(row.department)} &middot; Sem ${escapeHtml(row.semester)}</td>
          <td class="px-6 py-3 text-slate-700">${escapeHtml(row.classes_attended)}</td>
          <td class="px-6 py-3 text-slate-600">${escapeHtml(row.total_classes)}</td>
          <td class="px-6 py-3">
            <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${pctColor}">
              ${escapeHtml(row.percentage)}%
            </span>
          </td>
        </tr>`;
    })
    .join("");
}

function renderDailyLog(records) {
  logCount.textContent = `${records.length} record${records.length === 1 ? "" : "s"}`;
  if (!records.length) {
    dailyLogBody.innerHTML = `
      <tr><td colspan="7" class="px-6 py-8 text-center text-slate-400">No attendance records match the current filter.</td></tr>`;
    return;
  }
  dailyLogBody.innerHTML = records
    .map(
      (rec) => `
      <tr class="hover:bg-slate-50">
        <td class="px-6 py-3 text-slate-700">${escapeHtml(rec.date)}</td>
        <td class="px-6 py-3 text-slate-600">${escapeHtml(rec.time)}</td>
        <td class="px-6 py-3 font-medium text-slate-900">${escapeHtml(rec.roll_no)}</td>
        <td class="px-6 py-3 text-slate-700">${escapeHtml(rec.name)}</td>
        <td class="px-6 py-3">
          <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-indigo-50 text-indigo-700">
            ${escapeHtml(rec.subject)}
          </span>
        </td>
        <td class="px-6 py-3 font-mono text-xs text-slate-500">${escapeHtml(rec.distance.toFixed(4))}</td>
        <td class="px-6 py-3 text-right">
          <button type="button" data-delete-id="${rec.id}"
                  class="px-3 py-1 rounded-md text-xs font-medium bg-rose-50 text-rose-700 hover:bg-rose-100">
            Delete
          </button>
        </td>
      </tr>`
    )
    .join("");
}

async function loadReports() {
  const qs = buildQueryParams();
  const url = qs ? `/api/reports?${qs}` : "/api/reports";
  try {
    const data = await apiFetch(url);
    totalClassesBadge.textContent = data.total_classes;
    renderSummary(data.student_summary);
    renderDailyLog(data.daily_log);

    // Keep subject dropdown synced with any newly added subjects.
    const current = subjectFilter.value;
    subjectFilter.innerHTML =
      `<option value="">All subjects</option>` +
      data.subjects
        .map(
          (subj) =>
            `<option value="${escapeHtml(subj)}" ${subj === current ? "selected" : ""}>${escapeHtml(subj)}</option>`
        )
        .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

filterForm.addEventListener("submit", (e) => {
  e.preventDefault();
  loadReports();
});

clearFiltersBtn.addEventListener("click", () => {
  startDateInput.value = "";
  endDateInput.value = "";
  subjectFilter.value = "";
  rollFilter.value = "";
  loadReports();
});

exportCsvBtn.addEventListener("click", () => {
  const qs = buildQueryParams();
  window.location.href = qs ? `/api/reports/export?${qs}` : "/api/reports/export";
});

dailyLogBody.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-delete-id]");
  if (!btn) return;
  const id = btn.getAttribute("data-delete-id");
  if (!window.confirm("Delete this attendance entry permanently?")) return;

  try {
    await apiFetch(`/api/attendance/${id}`, { method: "DELETE" });
    showToast("Attendance entry deleted.", "success");
    await loadReports();
  } catch (err) {
    showToast(err.message, "error");
  }
});

loadReports();
