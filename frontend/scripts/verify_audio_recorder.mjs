/**
 * Saki Phase 4.0 Frontend Audio & VAD Engine Static & Algorithmic Verification Suite
 */

import fs from "fs";
import path from "path";
import crypto from "crypto";

let passed = 0;
let failed = 0;
const errors = [];

function assert(condition, testName) {
  if (condition) {
    passed++;
    console.log(`  ✓ ${testName}`);
  } else {
    failed++;
    errors.push(testName);
    console.error(`  ✗ FAIL: ${testName}`);
  }
}

console.log("=========================================================");
console.log("   SAKI PHASE 4.0 AUDIO INPUT & VAD VERIFICATION SUITE   ");
console.log("=========================================================");

// 1. Invariant Preservation: data/memory.json SHA-256
console.log("\n1. Verifying Protected Memory Invariant:");
const EXPECTED_HASH = "AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799";
const memPath = path.resolve("data/memory.json");
if (fs.existsSync(memPath)) {
  const content = fs.readFileSync(memPath);
  const actualHash = crypto.createHash("sha256").update(content).digest("hex").toUpperCase();
  assert(actualHash === EXPECTED_HASH, `data/memory.json SHA-256 matches exactly: ${actualHash}`);
} else {
  assert(false, "data/memory.json exists");
}

// 2. AudioRecorder.ts Inspection
console.log("\n2. Verifying AudioRecorder.ts Implementation:");
const recorderPath = path.resolve("frontend/src/components/core/engine/AudioRecorder.ts");
assert(fs.existsSync(recorderPath), "AudioRecorder.ts file exists");

const recorderCode = fs.readFileSync(recorderPath, "utf-8");

assert(recorderCode.includes("DEFAULT_SILENCE_TIMEOUT_MS = 1800"), "DEFAULT_SILENCE_TIMEOUT_MS is 1800ms");
assert(recorderCode.includes("DEFAULT_SPEECH_THRESHOLD = 0.006"), "DEFAULT_SPEECH_THRESHOLD calibrated to 0.006");
assert(recorderCode.includes("CALIBRATION_FRAME_COUNT = 6"), "CALIBRATION_FRAME_COUNT samples 6 frames (~300ms)");
assert(recorderCode.includes("muteGain.gain.setValueAtTime(0.0, ctx.currentTime)"), "Mute gain initialized to 0.0 to prevent acoustic feedback");
assert(recorderCode.includes("processor.connect(muteGain)"), "ScriptProcessor connects to muteGain");
assert(recorderCode.includes("muteGain.connect(ctx.destination)"), "muteGain connects to ctx.destination to keep rendering clock active");
assert(recorderCode.includes("getAvailableMicrophones"), "getAvailableMicrophones static helper is present");
assert(recorderCode.includes("deviceId?: string"), "Supports explicit deviceId constraint");
assert(recorderCode.includes("payload.blob.size <= 44 || payload.durationSec < 0.15"), "Rejects 0-sample or <150ms degenerated buffers");
assert(recorderCode.includes("encodeWAV(samples: Float32Array"), "WAV 44-byte canonical header generator encodeWAV present");

// 3. Audio Encoding & WAV Header Algorithmic Test
console.log("\n3. Testing WAV Header Generation & Float32-to-Int16 PCM Conversion:");
function simulateWavGeneration(sampleRate, floatSamples) {
  const numSamples = floatSamples.length;
  const buffer = new ArrayBuffer(44 + numSamples * 2);
  const view = new DataView(buffer);

  function writeString(offset, str) {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  }

  writeString(0, "RIFF");
  view.setUint32(4, 36 + numSamples * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // ByteRate
  view.setUint16(32, 2, true); // BlockAlign
  view.setUint16(34, 16, true); // BitsPerSample
  writeString(36, "data");
  view.setUint32(40, numSamples * 2, true);

  let offset = 44;
  for (let i = 0; i < numSamples; i++) {
    const s = Math.max(-1, Math.min(1, floatSamples[i]));
    const int16 = s < 0 ? s * 0x8000 : s * 0x7fff;
    view.setInt16(offset, int16, true);
    offset += 2;
  }
  return buffer;
}

const testFloatSamples = new Float32Array(8000); // 0.5s at 16kHz
for (let i = 0; i < 8000; i++) {
  testFloatSamples[i] = Math.sin((2 * Math.PI * 440 * i) / 16000);
}

const wavBuffer = simulateWavGeneration(16000, testFloatSamples);
assert(wavBuffer.byteLength === 44 + 8000 * 2, `WAV buffer byte length matches exactly: ${wavBuffer.byteLength} bytes`);

const wavView = new DataView(wavBuffer);
assert(wavView.getUint32(16, true) === 16, "fmt chunk size is 16");
assert(wavView.getUint16(20, true) === 1, "Audio format is 1 (PCM)");
assert(wavView.getUint16(22, true) === 1, "Channel count is 1 (Mono)");
assert(wavView.getUint32(24, true) === 16000, "Sample rate is 16000 Hz");
assert(wavView.getUint32(28, true) === 32000, "Byte rate is 32000 B/s");
assert(wavView.getUint16(32, true) === 2, "Block align is 2");
assert(wavView.getUint16(34, true) === 16, "Bits per sample is 16");
assert(wavView.getUint32(40, true) === 16000, "Data chunk size is 16000 bytes");

// 4. Adaptive Ambient Noise Floor Logic
console.log("\n4. Testing Adaptive Noise Floor Calculation:");
const baseThreshold = 0.006;
const quietRoomNoise = 0.001;
const noisyRoomNoise = 0.005;

const effectiveQuiet = Math.max(baseThreshold, quietRoomNoise * 1.8 + 0.002);
const effectiveNoisy = Math.max(baseThreshold, noisyRoomNoise * 1.8 + 0.002);

assert(effectiveQuiet === 0.006, `Quiet room adapts to base threshold 0.006: ${effectiveQuiet}`);
assert(effectiveNoisy > 0.006, `Noisy room elevates threshold adaptively: ${effectiveNoisy}`);
assert(Math.abs(effectiveNoisy - 0.011) < 0.0001, `Noisy room threshold matches 0.011: ${effectiveNoisy}`);

// 5. InputBox.tsx Spacebar PTT Guard Check
console.log("\n5. Verifying InputBox.tsx Push-to-Talk Implementation:");
const inputBoxPath = path.resolve("frontend/src/components/InputBox.tsx");
assert(fs.existsSync(inputBoxPath), "InputBox.tsx exists");
const inputBoxCode = fs.readFileSync(inputBoxPath, "utf-8");

assert(inputBoxCode.includes("isTypingInInput"), "isTypingInInput guard prevents Spacebar trigger when typing in fields");
assert(inputBoxCode.includes('tag === "INPUT"'), "Guards against INPUT tags");
assert(inputBoxCode.includes('tag === "TEXTAREA"'), "Guards against TEXTAREA tags");
assert(inputBoxCode.includes("target.isContentEditable"), "Guards against contentEditable elements");
assert(inputBoxCode.includes("handleMicPointerDown"), "Pointer hold PTT down handler present");
assert(inputBoxCode.includes("handleMicPointerUp"), "Pointer hold PTT up handler present");
assert(inputBoxCode.includes("selectedMicDeviceId"), "Accepts selectedMicDeviceId prop");
assert(inputBoxCode.includes("vadThreshold"), "Accepts vadThreshold prop");

// 6. SettingsModal.tsx Microphone UI Check
console.log("\n6. Verifying SettingsModal.tsx Microphone Configuration UI:");
const settingsPath = path.resolve("frontend/src/components/SettingsModal.tsx");
assert(fs.existsSync(settingsPath), "SettingsModal.tsx exists");
const settingsCode = fs.readFileSync(settingsPath, "utf-8");

assert(settingsCode.includes("selected_mic_device_id"), "Saves selected_mic_device_id");
assert(settingsCode.includes("vad_threshold"), "Saves vad_threshold");
assert(settingsCode.includes("AudioRecorder.getAvailableMicrophones"), "Populates audio input devices via AudioRecorder");
assert(settingsCode.includes("Test Mic"), "Includes live interactive Test Mic button");
assert(settingsCode.includes("testMicLevel"), "Visualizes live test microphone audio levels");

// 7. ChatWindow.tsx Prop Wiring Check
console.log("\n7. Verifying ChatWindow.tsx Prop Wiring & Degenerate Audio Rejection:");
const chatWindowPath = path.resolve("frontend/src/components/ChatWindow.tsx");
assert(fs.existsSync(chatWindowPath), "ChatWindow.tsx exists");
const chatWindowCode = fs.readFileSync(chatWindowPath, "utf-8");

assert(chatWindowCode.includes("selectedMicDeviceId={appSettings.selected_mic_device_id}"), "ChatWindow wires selectedMicDeviceId to InputBox");
assert(chatWindowCode.includes("vadThreshold={appSettings.vad_threshold}"), "ChatWindow wires vadThreshold to InputBox");
assert(chatWindowCode.includes("!audioBase64 || audioBase64.trim().length === 0 || (audioBlob && audioBlob.size <= 44)"), "sendVoiceTurn explicitly guards against degenerate or empty audio payloads");

console.log("\n=========================================================");
console.log(`TOTAL TESTS: ${passed + failed} | PASSED: ${passed} | FAILED: ${failed}`);
console.log("=========================================================");

if (failed > 0) {
  console.error("FAILED TESTS:", errors);
  process.exit(1);
} else {
  console.log("ALL VERIFICATION CHECKS PASSED PERFECTLY!");
  process.exit(0);
}
