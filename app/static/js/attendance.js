/**
 * Live attendance recognition loop:
 * - Loads enrolled student 128-d descriptors from the server.
 * - Matches each detected face by Euclidean distance < 0.5.
 * - Requires the SAME student match in 3 consecutive frames before marking.
 * - Displays "Unknown", "Marked", or "Already marked today" on canvas & log.
 */

const THRESHOLD = (window.FACETRACK_CONFIG && window.FACETRACK_CONFIG.threshold) || 0.5;
const CONSECUTIVE_REQUIRED =
  (window.FACETRACK_CONFIG && window.FACETRACK_CONFIG.consecutiveFrames) || 3;

let enrolledStudents = [];
let modelsLoaded = false;
let running = false;
let detectTimer = null;
let inFlightRequest = false;

// Stability tracker for consecutive frames
let lastCandidateId = null;
let consecutiveHits = 0;

// In-session cache to avoid spamming the API after a student is handled for the current subject
let sessionStatuses = new Map(); // student_id -> { label, color, subject }

const video = document.getElementById("attendanceVideo");
const overlay = document.getElementById("attendanceOverlay");
const subjectSelect = document.getElementById("subjectSelect");
const subjectInput = document.getElementById("subjectInput");
const openCameraBtn = document.getElementById("openCameraBtn");
const switchCameraBtn = document.getElementById("switchCameraBtn");
const switchCameraLabel = document.getElementById("switchCameraLabel");
const startBtn = document.getElementById("startAttendanceBtn");
const stopBtn = document.getElementById("stopAttendanceBtn");
const enrolledCountEl = document.getElementById("enrolledCount");
const lastDecisionEl = document.getElementById("lastDecision");
const sessionLog = document.getElementById("sessionLog");

let cameraOpen = false;
let currentFacingMode = "user";

function getSelectedSubject() {
  if (subjectSelect && subjectSelect.value !== "__custom__") {
    return subjectSelect.value.trim();
  }
  return subjectInput.value.trim();
}

if (subjectSelect) {
  subjectSelect.addEventListener("change", () => {
    if (subjectSelect.value === "__custom__") {
      subjectInput.classList.remove("hidden");
      subjectInput.value = "";
      subjectInput.focus();
    } else {
      subjectInput.classList.add("hidden");
      subjectInput.value = subjectSelect.value;
    }
  });
}

function appendSessionLog(title, subtitle, status) {
  if (sessionLog.querySelector("li.text-slate-400")) {
    sessionLog.innerHTML = "";
  }
  const badgeClasses = {
    marked: "bg-emerald-50 border-emerald-200 text-emerald-800",
    already_marked: "bg-amber-50 border-amber-200 text-amber-800",
    error: "bg-rose-50 border-rose-200 text-rose-800",
  };
  const li = document.createElement("li");
  li.className = `rounded-lg border px-3 py-2 ${badgeClasses[status] || "bg-slate-50 border-slate-200"}`;
  const timeNow = new Date().toLocaleTimeString();
  li.innerHTML = `
    <div class="font-semibold text-xs">${escapeHtml(title)}</div>
    <div class="text-[11px] opacity-80 mt-0.5">${escapeHtml(subtitle)} &middot; ${escapeHtml(timeNow)}</div>
  `;
  sessionLog.prepend(li);
}

function findBestMatch(descriptor) {
  let bestStudent = null;
  let bestDistance = Infinity;
  for (const stu of enrolledStudents) {
    const dist = computeEuclideanDistance(descriptor, stu.face_descriptor);
    if (dist < bestDistance) {
      bestDistance = dist;
      bestStudent = stu;
    }
  }
  if (bestStudent && bestDistance < THRESHOLD) {
    return { student: bestStudent, distance: bestDistance };
  }
  return { student: null, distance: bestDistance };
}

function drawLabeledBox(ctx, box, label, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 3;
  ctx.strokeRect(box.x, box.y, box.width, box.height);

  ctx.font = "bold 14px system-ui, sans-serif";
  const textWidth = ctx.measureText(label).width;
  const labelHeight = 24;
  const labelY = box.y > labelHeight + 4 ? box.y - labelHeight - 2 : box.y + box.height + 2;

  ctx.fillStyle = color;
  ctx.fillRect(box.x, labelY, textWidth + 14, labelHeight);
  ctx.fillStyle = "#ffffff";
  ctx.fillText(label, box.x + 7, labelY + 17);
}

async function submitMarkAttendance(student, distance, subject) {
  if (inFlightRequest) return;
  inFlightRequest = true;
  try {
    const res = await apiFetch("/api/attendance/mark", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id: student.id,
        subject,
        distance,
      }),
    });

    if (res.status === "marked") {
      sessionStatuses.set(student.id, { label: "Marked", color: "#10b981", subject });
      lastDecisionEl.textContent = `${student.name} — Marked`;
      appendSessionLog(`${student.name} (${student.roll_no})`, `Marked for ${subject} (d=${distance.toFixed(3)})`, "marked");
      showToast(`Marked: ${student.name}`, "success");
    } else {
      sessionStatuses.set(student.id, {
        label: "Already marked today",
        color: "#f59e0b",
        subject,
      });
      lastDecisionEl.textContent = `${student.name} — Already marked today`;
      appendSessionLog(
        `${student.name} (${student.roll_no})`,
        `Already marked today for ${subject}`,
        "already_marked"
      );
    }
  } catch (err) {
    lastDecisionEl.textContent = err.message;
    appendSessionLog("Error", err.message, "error");
    showToast(err.message, "error");
  } finally {
    inFlightRequest = false;
  }
}

async function runDetectionFrame() {
  if (!running || video.readyState < 2) return;

  const subject = getSelectedSubject();
  const displaySize = {
    width: video.videoWidth || 640,
    height: video.videoHeight || 480,
  };
  faceapi.matchDimensions(overlay, displaySize);
  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);

  try {
    const detections = await faceapi
      .detectAllFaces(video, new faceapi.SsdMobilenetv1Options({ minConfidence: 0.55 }))
      .withFaceLandmarks()
      .withFaceDescriptors();

    if (detections.length === 0) {
      lastCandidateId = null;
      consecutiveHits = 0;
      return;
    }

    const resized = faceapi.resizeResults(detections, displaySize);
    let primaryCandidateId = null;

    for (const det of resized) {
      const { student, distance } = findBestMatch(det.descriptor);
      if (!student) {
        drawLabeledBox(ctx, det.detection.box, "Unknown", "#e11d48");
        lastDecisionEl.textContent = "Unknown face detected";
        continue;
      }

      // Track stability across consecutive frames for single-person primary match.
      if (detections.length === 1) {
        primaryCandidateId = student.id;
        if (lastCandidateId === student.id) {
          consecutiveHits += 1;
        } else {
          lastCandidateId = student.id;
          consecutiveHits = 1;
        }
      }

      const cached = sessionStatuses.get(student.id);
      if (cached && cached.subject === subject) {
        drawLabeledBox(
          ctx,
          det.detection.box,
          `${student.name} — ${cached.label}`,
          cached.color
        );
      } else {
        const progress =
          detections.length === 1
            ? `Verifying (${Math.min(consecutiveHits, CONSECUTIVE_REQUIRED)}/${CONSECUTIVE_REQUIRED})`
            : `d=${distance.toFixed(2)}`;
        drawLabeledBox(ctx, det.detection.box, `${student.name} (${progress})`, "#4f46e5");

        if (detections.length === 1 && consecutiveHits >= CONSECUTIVE_REQUIRED) {
          consecutiveHits = 0;
          await submitMarkAttendance(student, distance, subject);
        }
      }
    }

    if (primaryCandidateId === null) {
      lastCandidateId = null;
      consecutiveHits = 0;
    }
  } catch (err) {
    console.error("Detection frame error:", err);
  }
}

function stopSession() {
  running = false;
  cameraOpen = false;
  if (detectTimer) {
    clearInterval(detectTimer);
    detectTimer = null;
  }
  stopWebcam(video);
  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);
  if (openCameraBtn) openCameraBtn.disabled = false;
  startBtn.disabled = !modelsLoaded || enrolledStudents.length === 0;
  stopBtn.disabled = true;
  if (subjectSelect) subjectSelect.disabled = false;
  subjectInput.disabled = false;
  lastDecisionEl.textContent = "Session stopped.";
}

async function openCameraPreview(forceRestart = false) {
  if (cameraOpen && !forceRestart) return;
  if (openCameraBtn) openCameraBtn.disabled = true;
  try {
    stopWebcam(video);
    const ctx = overlay.getContext("2d");
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    await startWebcam(video, currentFacingMode);
    cameraOpen = true;
    stopBtn.disabled = false;
    if (switchCameraLabel) {
      switchCameraLabel.textContent = currentFacingMode === "user" ? "Rotate (Front)" : "Rotate (Back)";
    }
    if (!running) {
      lastDecisionEl.textContent = "Camera preview open.";
    }
  } catch (err) {
    if (openCameraBtn) openCameraBtn.disabled = false;
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  }
}

if (switchCameraBtn) {
  switchCameraBtn.addEventListener("click", async () => {
    currentFacingMode = currentFacingMode === "user" ? "environment" : "user";
    lastCandidateId = null;
    consecutiveHits = 0;
    await openCameraPreview(true);
    showToast(
      `Switched to ${currentFacingMode === "user" ? "front" : "back"} camera.`,
      "info"
    );
  });
}

async function init() {
  // Open webcam preview automatically on page load.
  openCameraPreview();
  try {
    await loadFaceModels((msg) => setBanner("statusBanner", msg, "info"));
    modelsLoaded = true;

    setBanner("statusBanner", "Fetching enrolled student descriptors…", "info");
    enrolledStudents = await apiFetch("/api/students?include_descriptors=true");
    enrolledCountEl.textContent = `Enrolled profiles loaded: ${enrolledStudents.length}`;

    if (enrolledStudents.length === 0) {
      setBanner(
        "statusBanner",
        "No students are registered yet. Register at least one student first.",
        "warning"
      );
      startBtn.disabled = true;
      return;
    }

    startBtn.disabled = false;
    setBanner(
      "statusBanner",
      `Ready! Loaded ${enrolledStudents.length} student profile(s). Pick a subject and click Start Session.`,
      "success"
    );
  } catch (err) {
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  }
}

if (openCameraBtn) {
  openCameraBtn.addEventListener("click", () => openCameraPreview(false));
}

startBtn.addEventListener("click", async () => {
  const subject = getSelectedSubject();
  if (!subject) {
    showToast("Please select or enter a subject before starting.", "warning");
    (subjectSelect && subjectSelect.value !== "__custom__" ? subjectSelect : subjectInput).focus();
    return;
  }

  // Clear previous subject cache when switching subjects.
  sessionStatuses = new Map();
  lastCandidateId = null;
  consecutiveHits = 0;

  startBtn.disabled = true;
  try {
    if (!cameraOpen) {
      await startWebcam(video, currentFacingMode);
      cameraOpen = true;
    }
    if (openCameraBtn) openCameraBtn.disabled = true;
    running = true;
    stopBtn.disabled = false;
    if (subjectSelect) subjectSelect.disabled = true;
    subjectInput.disabled = true;
    setBanner(
      "statusBanner",
      `Attendance session active for "${subject}". Hold face steady for ${CONSECUTIVE_REQUIRED} consecutive frames.`,
      "success"
    );
    detectTimer = setInterval(runDetectionFrame, 450);
  } catch (err) {
    startBtn.disabled = false;
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  }
});

stopBtn.addEventListener("click", stopSession);
window.addEventListener("beforeunload", stopSession);
init();
