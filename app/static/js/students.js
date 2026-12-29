/**
 * Student management page: live search, edit modal, delete confirmation.
 */

let allStudents = [];
let pendingDeleteId = null;

const searchInput = document.getElementById("studentSearch");
const tableBody = document.getElementById("studentsTableBody");
const studentCount = document.getElementById("studentCount");

const editModal = document.getElementById("editModal");
const editForm = document.getElementById("editStudentForm");
const cancelEditBtn = document.getElementById("cancelEditBtn");

const deleteModal = document.getElementById("deleteModal");
const deleteModalText = document.getElementById("deleteModalText");
const cancelDeleteBtn = document.getElementById("cancelDeleteBtn");
const confirmDeleteBtn = document.getElementById("confirmDeleteBtn");

function renderTable(students) {
  studentCount.textContent = `${students.length} student${students.length === 1 ? "" : "s"}`;
  if (students.length === 0) {
    tableBody.innerHTML = `
      <tr>
        <td colspan="5" class="px-6 py-10 text-center text-slate-400">No matching students found.</td>
      </tr>`;
    return;
  }

  tableBody.innerHTML = students
    .map(
      (stu) => `
      <tr class="hover:bg-slate-50">
        <td class="px-6 py-3 font-medium text-slate-900">${escapeHtml(stu.roll_no)}</td>
        <td class="px-6 py-3 text-slate-700">${escapeHtml(stu.name)}</td>
        <td class="px-6 py-3 text-slate-600">${escapeHtml(stu.department)}</td>
        <td class="px-6 py-3 text-slate-600">Sem ${escapeHtml(stu.semester)}</td>
        <td class="px-6 py-3 text-right space-x-2">
          <button type="button" data-action="edit" data-id="${stu.id}"
                  class="px-3 py-1.5 rounded-md text-xs font-medium bg-indigo-50 text-indigo-700 hover:bg-indigo-100">
            Edit
          </button>
          <button type="button" data-action="delete" data-id="${stu.id}"
                  class="px-3 py-1.5 rounded-md text-xs font-medium bg-rose-50 text-rose-700 hover:bg-rose-100">
            Delete
          </button>
        </td>
      </tr>`
    )
    .join("");
}

async function loadStudents(query = "") {
  try {
    const url = query ? `/api/students?q=${encodeURIComponent(query)}` : "/api/students";
    allStudents = await apiFetch(url);
    renderTable(allStudents);
  } catch (err) {
    tableBody.innerHTML = `
      <tr>
        <td colspan="5" class="px-6 py-8 text-center text-rose-600">${escapeHtml(err.message)}</td>
      </tr>`;
    showToast(err.message, "error");
  }
}

tableBody.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = Number(btn.getAttribute("data-id"));
  const student = allStudents.find((s) => s.id === id);
  if (!student) return;

  if (btn.getAttribute("data-action") === "edit") {
    document.getElementById("editStudentId").value = student.id;
    document.getElementById("editRollNo").value = student.roll_no;
    document.getElementById("editName").value = student.name;
    document.getElementById("editDepartment").value = student.department;
    document.getElementById("editSemester").value = student.semester;
    editModal.classList.remove("hidden");
  } else if (btn.getAttribute("data-action") === "delete") {
    pendingDeleteId = student.id;
    deleteModalText.textContent = `Delete ${student.name} (${student.roll_no})? All of their attendance records will also be permanently deleted.`;
    deleteModal.classList.remove("hidden");
  }
});

let searchTimer = null;
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadStudents(searchInput.value.trim()), 200);
});

cancelEditBtn.addEventListener("click", () => editModal.classList.add("hidden"));
editForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("editStudentId").value;
  const payload = {
    roll_no: document.getElementById("editRollNo").value.trim(),
    name: document.getElementById("editName").value.trim(),
    department: document.getElementById("editDepartment").value.trim(),
    semester: parseInt(document.getElementById("editSemester").value, 10),
  };

  try {
    await apiFetch(`/api/students/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    editModal.classList.add("hidden");
    showToast("Student updated.", "success");
    await loadStudents(searchInput.value.trim());
  } catch (err) {
    showToast(err.message, "error");
  }
});

cancelDeleteBtn.addEventListener("click", () => {
  pendingDeleteId = null;
  deleteModal.classList.add("hidden");
});

confirmDeleteBtn.addEventListener("click", async () => {
  if (!pendingDeleteId) return;
  try {
    await apiFetch(`/api/students/${pendingDeleteId}`, { method: "DELETE" });
    showToast("Student and their attendance records deleted.", "success");
    pendingDeleteId = null;
    deleteModal.classList.add("hidden");
    await loadStudents(searchInput.value.trim());
  } catch (err) {
    showToast(err.message, "error");
  }
});

loadStudents();
