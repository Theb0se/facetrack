/**
 * Student registration workflow:
 * - Loads pinned @vladmandic/face-api models.
 * - Captures 3 webcam samples, requiring EXACTLY one face per sample.
 * - Averages the 3 x 128-d descriptors into a single profile before submitting.
 */

const REQUIRED_SAMPLES = 3;
let samples = [];
let modelsReady = false;
let cameraActive = false;
let currentFacingMode = "user";

const video = document.getElementById("registerVideo");
const overlay = document.getElementById("registerOverlay");
const startCameraBtn = document.getElementById("startCameraBtn");
const switchCameraBtn = document.getElementById("switchCameraBtn");
const switchCameraLabel = document.getElementById("switchCameraLabel");
const captureBtn = document.getElementById("captureBtn");
const resetSamplesBtn = document.getElementById("resetSamplesBtn");
const submitRegisterBtn = document.getElementById("submitRegisterBtn");
const sampleBadge = document.getElementById("sampleBadge");
const registerForm = document.getElementById("registerForm");

function updateSampleUI() {
  sampleBadge.textContent = `${samples.length} / ${REQUIRED_SAMPLES} samples`;
  for (let i = 1; i <= REQUIRED_SAMPLES; i++) {
    const slot = document.getElementById(`slot${i}`);
    if (i <= samples.length) {
      slot.className =
        "rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-center text-xs font-semibold text-emerald-700";
      slot.textContent = `Sample ${i} Captured`;
    } else {
      slot.className =
        "rounded-lg border border-dashed border-slate-300 p-3 text-center text-xs text-slate-400";
      slot.textContent = `Sample ${i}`;
    }
  }
  resetSamplesBtn.disabled = samples.length === 0;
  captureBtn.disabled = !cameraActive || !modelsReady || samples.length >= REQUIRED_SAMPLES;
  submitRegisterBtn.disabled = samples.length !== REQUIRED_SAMPLES;
}

function averageDescriptors(descriptorList) {
  const len = descriptorList[0].length;
  const averaged = new Array(len).fill(0);
  for (const desc of descriptorList) {
    for (let i = 0; i < len; i++) {
      averaged[i] += desc[i];
    }
  }
  return averaged.map((val) => val / descriptorList.length);
}

function drawFaceBox(detection) {
  const displaySize = {
    width: video.videoWidth || 640,
    height: video.videoHeight || 480,
  };
  faceapi.matchDimensions(overlay, displaySize);
  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);
  if (!detection) return;

  const resized = faceapi.resizeResults(detection, displaySize);
  const { x, y, width, height } = resized.detection.box;
  ctx.strokeStyle = "#10b981";
  ctx.lineWidth = 3;
  ctx.strokeRect(x, y, width, height);
}

function clearOverlay() {
  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);
}

async function openCamera() {
  startCameraBtn.disabled = true;
  try {
    stopWebcam(video);
    clearOverlay();
    await startWebcam(video, currentFacingMode);
    cameraActive = true;
    updateSampleUI();
    if (switchCameraLabel) {
      switchCameraLabel.textContent = currentFacingMode === "user" ? "Rotate (Front)" : "Rotate (Back)";
    }
    if (modelsReady) {
      setBanner("statusBanner", "Camera ready. Position one face clearly and capture 3 samples.", "success");
    }
  } catch (err) {
    startCameraBtn.disabled = false;
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  }
}

if (switchCameraBtn) {
  switchCameraBtn.addEventListener("click", async () => {
    currentFacingMode = currentFacingMode === "user" ? "environment" : "user";
    await openCamera();
    showToast(
      `Switched to ${currentFacingMode === "user" ? "front" : "back"} camera.`,
      "info"
    );
  });
}

async function init() {
  // Open camera immediately so the user sees the live preview while models load.
  openCamera();
  try {
    await loadFaceModels((msg) => setBanner("statusBanner", msg, "info"));
    modelsReady = true;
    if (cameraActive) {
      updateSampleUI();
      setBanner("statusBanner", "Models loaded and camera ready. Capture 3 samples with one face visible.", "success");
    } else {
      startCameraBtn.disabled = false;
      setBanner("statusBanner", "Models loaded. Click 'Start Camera' to begin capturing 3 samples.", "success");
    }
  } catch (err) {
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  }
}

startCameraBtn.addEventListener("click", openCamera);

captureBtn.addEventListener("click", async () => {
  if (!cameraActive || !modelsReady) return;
  captureBtn.disabled = true;
  setBanner("statusBanner", "Analyzing frame for a single face…", "info");

  try {
    const detections = await faceapi
      .detectAllFaces(video, new faceapi.SsdMobilenetv1Options({ minConfidence: 0.6 }))
      .withFaceLandmarks()
      .withFaceDescriptors();

    if (detections.length === 0) {
      clearOverlay();
      setBanner("statusBanner", "No face detected. Please face the camera clearly and try again.", "warning");
      showToast("No face detected.", "warning");
      return;
    }
    if (detections.length > 1) {
      clearOverlay();
      setBanner(
        "statusBanner",
        `Multiple faces detected (${detections.length}). Exactly one face must be in the frame.`,
        "warning"
      );
      showToast("Please ensure only one face is visible.", "warning");
      return;
    }

    drawFaceBox(detections[0]);
    samples.push(Array.from(detections[0].descriptor));

    if (samples.length < REQUIRED_SAMPLES) {
      setBanner(
        "statusBanner",
        `Captured sample ${samples.length} of ${REQUIRED_SAMPLES}. Shift slightly and capture again.`,
        "success"
      );
      showToast(`Sample ${samples.length} captured!`, "success");
    } else {
      setBanner(
        "statusBanner",
        "All 3 face samples captured! Fill in the student details and click Register Student.",
        "success"
      );
      showToast("All 3 samples captured!", "success");
    }
  } catch (err) {
    setBanner("statusBanner", `Face capture failed: ${err.message}`, "error");
    showToast("Face capture failed.", "error");
  } finally {
    updateSampleUI();
  }
});

resetSamplesBtn.addEventListener("click", () => {
  samples = [];
  clearOverlay();
  updateSampleUI();
  setBanner("statusBanner", "Samples cleared. Capture 3 fresh samples.", "info");
});

registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (samples.length !== REQUIRED_SAMPLES) {
    showToast("Please capture 3 face samples before registering.", "warning");
    return;
  }

  const payload = {
    roll_no: document.getElementById("rollNo").value.trim(),
    name: document.getElementById("studentName").value.trim(),
    department: document.getElementById("department").value.trim(),
    semester: parseInt(document.getElementById("semester").value, 10),
    face_descriptor: averageDescriptors(samples),
  };

  submitRegisterBtn.disabled = true;
  try {
    const created = await apiFetch("/api/students", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast(`Registered ${created.name} (${created.roll_no}) successfully!`, "success");
    setBanner(
      "statusBanner",
      `Student ${created.name} (${created.roll_no}) registered. Ready for the next student.`,
      "success"
    );
    registerForm.reset();
    document.getElementById("department").value = payload.department;
    samples = [];
    clearOverlay();
  } catch (err) {
    setBanner("statusBanner", err.message, "error");
    showToast(err.message, "error");
  } finally {
    updateSampleUI();
  }
});

window.addEventListener("beforeunload", () => stopWebcam(video));
init();
