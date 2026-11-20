// Firebase web config for the "phantom" project. Not a secret: it identifies the project.
export const firebaseConfig = {
  apiKey: "AIzaSyCsK71HWaReXMKIAO319kVxHyMSYxoITy8",
  authDomain: "phantom-251cd.firebaseapp.com",
  projectId: "phantom-251cd",
  storageBucket: "phantom-251cd.firebasestorage.app",
  messagingSenderId: "418469259473",
  appId: "1:418469259473:web:00dba2d4132aea1815fdf0",
};

// App Check. reCAPTCHA Enterprise (Fraud Defense) site key, used by the hosted site. Not a secret. A PHANTOM station
// with appcheck-debug.local.js uses its registered debug token instead (allowed by the hackathon rules).
export const APP_CHECK_SITE_KEY = "6LcsPyouAAAAADsC-689-cDXqi4E2I0MiE4-xUE7";

export const CLOUD_MODEL = "gemini-3.5-flash-lite";
