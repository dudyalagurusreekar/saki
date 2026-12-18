# SAKI — PERSONAL AI COMPANION
## PHASE 5 USER GUIDE & OPERATIONS MANUAL

Welcome to your unified Saki Personal AI Companion desktop application! Saki is your local, intelligent, voice-activated 3D companion equipped with natural conversation, real-time lip-sync, long-term personal memory, and instant barge-in interruption.

---

## 1. QUICK START: LAUNCHING SAKI

You can launch Saki through either of two convenient single-action entry points:

### Option A: Desktop Shortcut (Recommended)
1. Double-click the **Saki AI Companion** shortcut icon directly on your Windows Desktop:
   ```
   C:\Users\gurus\Desktop\Saki AI Companion.lnk
   ```
2. The launcher will automatically verify your local services, ensure port availability, initialize the backend and frontend, and open the single native desktop companion window.

### Option B: Batch Launcher
1. Navigate to `C:\Users\gurus\work\saki`
2. Double-click `run_saki_desktop.bat`

> [!NOTE]
> You no longer need to open separate terminal windows or start Python and Node manually. The desktop launcher manages everything in one single action.

---

## 2. THE 3D SAKI AVATAR EXPERIENCE

Saki's canonical 3D avatar is fully integrated directly into the workspace using hardware-accelerated 60 FPS WebGL:

- **Conversational Companion View:**
  - In the everyday chat workspace, Saki appears in a dedicated companion panel on the right side of your conversation stream.
  - Saki gestures contextually, nods attentively while listening, shifts posture during idle moments, and reacts with natural facial expressions.
- **Full-Screen Avatar Presence:**
  - Click the **CORE** view button in the top bar to immerse yourself in a full-screen 3D companion experience.
  - Toggle between 3D Avatar and Energy Core via the header pill.
- **Interactive Camera Controls:**
  - **Left-Click + Drag:** Orbit and rotate the camera angle around Saki.
  - **Mouse Scroll:** Zoom closer to inspect facial detail or zoom out for full-body view.
  - **Reset View Button:** Click the "Reset View" button in the upper-right corner of the 3D viewport to return to the calibrated portrait companion framing.
- **Show/Hide 3D Avatar:**
  - Click the **🌸 3D AVATAR** button in the top navigation bar to toggle the avatar panel on or off anytime.

---

## 3. VOICE CONVERSATION & WAKE-WORD ACTIVATION

Saki provides natural, hands-free two-way voice conversations with local Voice Activity Detection (VAD):

### 3.1 Hands-Free Wake-Word: "Hey Saki"
1. Simply speak aloud: **"Hey Saki"** (or "Hi Saki" / "Okay Saki").
2. A glowing notification badge will appear: `"Hey Saki" detected! Listening...`
3. Saki will immediately nod, look attentive, and arm the microphone.
4. Speak your query naturally. Saki's intelligent VAD detects when you finish speaking, transcribes your voice with Faster-Whisper, reasons through her neural matrix, and replies aloud using Kokoro neural TTS.

### 3.2 Push-to-Talk (PTT)
If you prefer manual control:
- **Mouse:** Click and hold the microphone button in the input dock. Speak your message and release the button to send.
- **Keyboard Spacebar:** Hold the `Spacebar` anywhere in the app to talk; release to send.
  > [!TIP]
  > Saki includes smart typing protection: when typing inside the text box or message area, the spacebar functions normally for writing spaces.

### 3.3 Visual State Badges
Look at the status badge in the top bar and avatar HUD to see Saki's real-time state:
- 🎙️ **LISTENING (Green pulse):** Microphone is active and capturing your voice.
- ⚙️ **PROCESSING / 🧠 THINKING (Yellow/Indigo pulse):** Transcribing speech and formulating response.
- 🔊 **SPEAKING (Rose pulse):** Saki is speaking aloud with synchronized 60 FPS lip movement.
- ◇ **STANDBY (Cyan/White):** Saki is in serene idle orbit, waiting for your cue.

---

## 4. INSTANT BARGE-IN INTERRUPTION

If Saki is speaking and you want to stop her or ask something else:
- **Just speak!** Saki's voice activity detector will recognize your voice and immediately cut off playback (< 10ms).
- Alternatively, tap the microphone button or press `Spacebar`.
- Saki immediately halts audio playback, neutralizes her lips to rest, flushes the audio buffer, and transitions seamlessly to listening to your new statement.

---

## 5. SETTINGS, MICROPHONE & LOCAL PRIVACY

Click the **Settings (`⚙️`)** icon in the sidebar or top bar to customize your companion:

1. **Microphone Device Selection:**
   - Select your preferred input microphone from the dropdown list.
   - Click **Test Microphone** to speak and visualize real-time input levels on the live audio meter.
2. **Speech Sensitivity (VAD):**
   - Adjust the slider to tune speech detection sensitivity to your room's ambient noise level.
3. **Voice Persona & Speed:**
   - Choose from high-fidelity Kokoro voices: `af_heart`, `af_bella`, `af_nicole`, `af_sky`, `am_adam`, `am_michael`.
   - Adjust voice playback speed (0.8x to 1.5x).
4. **Environment Themes:**
   - Toggle between **Night Sky** (deep cosmic glassmorphism) and **Clear Sky** (bright daytime atmosphere) with 1 click in the top bar (`🌙` / `☀️`).
5. **Local Privacy:**
   - Saki binds strictly to loopback (`127.0.0.1`).
   - Zero audio data leaves your machine for wake-word detection.

---

## 6. CLEAN SINGLE-ACTION SHUTDOWN

When you are finished using Saki:
- **Simply close the desktop window** (click the `X` button in the top-right corner).
- The Windows Job Object supervisor intercepts window closure and automatically terminates the FastAPI backend, Uvicorn server, and Next.js frontend processes.
- **Zero background processes or memory leaks remain.**
