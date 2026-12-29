/**
 * Shared client-side utilities: CSRF-aware fetch, escaping, toasts,
 * pinned @vladmandic/face-api model loading, and webcam helpers.
 */

const FACE_API_MODEL_URL =
  "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.14/model";

function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function escapeHtml(value) {
  const str = value === null || value === undefined ? "" : String(value);
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;

  const colors = {
    success: "bg-emerald-600 text-white",
    error: "bg-rose-600 text-white",
    warning: "bg-amber-500 text-slate-900",
    info: "bg-slate-800 text-white",
  };
  const toast = document.createElement("div");
  toast.className = `pointer-events-auto rounded-lg shadow-lg px-4 py-3 text-sm font-medium transition-opacity ${
    colors[type] || colors.info
  }`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = "0";
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function setBanner(elementId, message, variant = "info") {
  const el = document.getElementById(elementId);
  if (!el) return;
  const styles = {
    info: "mb-6 rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-800 px-4 py-3 text-sm",
    success:
      "mb-6 rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-800 px-4 py-3 text-sm",
    warning:
      "mb-6 rounded-xl border border-amber-200 bg-amber-50 text-amber-800 px-4 py-3 text-sm",
    error:
      "mb-6 rounded-xl border border-rose-200 bg-rose-50 text-rose-800 px-4 py-3 text-sm",
  };
  el.className = styles[variant] || styles.info;
  el.textContent = message;
}

async function apiFetch(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    headers.set("X-CSRF-Token", getCsrfToken());
  }

  let response;
  try {
    response = await fetch(url, { ...options, method, headers, credentials: "same-origin" });
  } catch (_networkErr) {
    throw new Error("Network error: unable to reach the server. Please check your connection.");
  }

  if (response.status === 401) {
    window.location.href = "/login";
    throw new Error("Your session has expired. Redirecting to sign in…");
  }

  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json();
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    if (payload && payload.detail) {
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload.detail)) {
        detail = payload.detail.map((d) => d.msg || String(d)).join("; ");
      }
    }
    throw new Error(detail);
  }
  return payload;
}

async function waitForFaceApi() {
  for (let i = 0; i < 60; i++) {
    if (window.faceapi) return;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(
    "Face recognition library failed to load from jsDelivr CDN. Check your internet connection and reload."
  );
}

async function loadFaceModels(onStatus) {
  await waitForFaceApi();
  if (onStatus) onStatus("Loading SSD MobileNetV1 face detector…");
  await faceapi.nets.ssdMobilenetv1.loadFromUri(FACE_API_MODEL_URL);
  if (onStatus) onStatus("Loading 68-point facial landmark model…");
  await faceapi.nets.faceLandmark68Net.loadFromUri(FACE_API_MODEL_URL);
  if (onStatus) onStatus("Loading face recognition descriptor model…");
  await faceapi.nets.faceRecognitionNet.loadFromUri(FACE_API_MODEL_URL);
}

async function startWebcam(videoElement, facingMode = "user") {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error(
      "Your browser does not support webcam access (or the page is not served over HTTPS/localhost)."
    );
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: { ideal: facingMode } },
      audio: false,
    });
    videoElement.srcObject = stream;
    await videoElement.play();
    return stream;
  } catch (err) {
    if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
      throw new Error(
        "Camera permission was denied. Please allow camera access in your browser settings and try again."
      );
    }
    if (err.name === "NotFoundError" || err.name === "DevicesNotFoundError") {
      throw new Error("No webcam was detected on this device.");
    }
    throw new Error(`Could not access camera: ${err.message}`);
  }
}

function stopWebcam(videoElement) {
  if (videoElement && videoElement.srcObject) {
    videoElement.srcObject.getTracks().forEach((track) => track.stop());
    videoElement.srcObject = null;
  }
}

function computeEuclideanDistance(vecA, vecB) {
  let sum = 0;
  for (let i = 0; i < vecA.length; i++) {
    const diff = vecA[i] - vecB[i];
    sum += diff * diff;
  }
  return Math.sqrt(sum);
}
