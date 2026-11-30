/**
 * Full-Duplex Patient Audio Engine with WebRTC AEC/Noise Suppression,
 * Persistent Mic Stream, Indefinite-Wait VAD, and AI Barge-In Support.
 */
let sharedMicStream = null;
let activeAudioEl = null;

export async function prewarmMicStream() {
  if (sharedMicStream && sharedMicStream.getAudioTracks().some((t) => t.readyState === 'live')) {
    return sharedMicStream;
  }
  sharedMicStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
      channelCount: 1,
    },
  });
  return sharedMicStream;
}

export function stopAllAiAudio() {
  if (activeAudioEl) {
    try {
      activeAudioEl.pause();
      activeAudioEl.currentTime = 0;
    } catch {
      // ignore
    }
    activeAudioEl = null;
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore
    }
  }
}

export function playBase64Audio(base64, mime = 'audio/mpeg', { onInterrupted } = {}) {
  return new Promise((resolve) => {
    stopAllAiAudio();
    if (!base64) {
      resolve({ completed: false, interrupted: false });
      return;
    }
    try {
      const audio = new Audio(`data:${mime};base64,${base64}`);
      activeAudioEl = audio;
      let done = false;

      const finish = (result) => {
        if (done) return;
        done = true;
        if (activeAudioEl === audio) activeAudioEl = null;
        resolve(result);
      };

      audio.onended = () => finish({ completed: true, interrupted: false });
      audio.onerror = () => finish({ completed: false, interrupted: false });
      audio.onpause = () => {
        if (!audio.ended) {
          onInterrupted?.();
          finish({ completed: false, interrupted: true });
        }
      };
      audio.play().catch((err) => {
        const blocked = err?.name === 'NotAllowedError';
        finish({ completed: false, interrupted: false, blocked });
      });
    } catch {
      resolve({ completed: false, interrupted: false });
    }
  });
}

export function speakWithBrowserFallback(text, speechLang = 'hi-IN') {
  return new Promise((resolve) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text) {
      resolve({ completed: false });
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = speechLang;
      utter.rate = 0.96;
      utter.onend = () => resolve({ completed: true });
      utter.onerror = () => resolve({ completed: false });
      window.speechSynthesis.speak(utter);
    } catch {
      resolve({ completed: false });
    }
  });
}

/**
 * Monitors mic during AI speech for human barge-in (interrupting AI naturally).
 */
export class BargeInWatcher {
  constructor({ onInterrupt }) {
    this.onInterrupt = onInterrupt;
    this.audioCtx = null;
    this.rafId = null;
    this.stopped = false;
  }

  async start() {
    this.stopped = false;
    try {
      const stream = await prewarmMicStream();
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.audioCtx = new AudioCtx();
      const source = this.audioCtx.createMediaStreamSource(stream);
      const analyser = this.audioCtx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);

      const data = new Uint8Array(analyser.frequencyBinCount);
      let consecutiveHotFrames = 0;

      const tick = () => {
        if (this.stopped) return;
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i += 1) {
          const v = (data[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / data.length);
        // Require sustained human voice (~6 frames) to avoid speaker bleed triggering false barge-in
        if (rms > 0.055) {
          consecutiveHotFrames += 1;
          if (consecutiveHotFrames >= 6) {
            this.stop();
            stopAllAiAudio();
            this.onInterrupt?.();
            return;
          }
        } else {
          consecutiveHotFrames = 0;
        }
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    } catch {
      // Mic permission not yet granted
    }
  }

  stop() {
    this.stopped = true;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.audioCtx?.close().catch(() => {});
    this.audioCtx = null;
  }
}

export class VoiceActivityRecorder {
  constructor({ onLevel, onSpeechStart, onAutoStop, patientMode = true, startHot = false }) {
    this.onLevel = onLevel;
    this.onSpeechStart = onSpeechStart;
    this.onAutoStop = onAutoStop;
    this.patientMode = patientMode;
    this.heardSpeech = startHot;
    this.stream = null;
    this.mediaRecorder = null;
    this.chunks = [];
    this.audioCtx = null;
    this.rafId = null;
    this.stopped = false;
    this.rolling = false;
  }

  _createRecorder() {
    const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus'
      : MediaRecorder.isTypeSupported('audio/webm')
      ? 'audio/webm'
      : '';

    this.chunks = [];
    this.mediaRecorder = mimeType
      ? new MediaRecorder(this.stream, { mimeType })
      : new MediaRecorder(this.stream);

    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) this.chunks.push(e.data);
    };
    this.mediaRecorder.start(250);
  }

  async start() {
    this.stopped = false;
    this.stream = await prewarmMicStream();
    this._createRecorder();

    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.audioCtx = new AudioCtx();
      const source = this.audioCtx.createMediaStreamSource(this.stream);
      const analyser = this.audioCtx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);

      const data = new Uint8Array(analyser.frequencyBinCount);
      let silenceStartedAt = null;
      let cycleStartedAt = performance.now();

      const tick = () => {
        if (this.stopped) return;
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i += 1) {
          const v = (data[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / data.length);
        this.onLevel?.(Math.min(1, rms * 6.5));

        const now = performance.now();
        if (rms > 0.025) {
          if (!this.heardSpeech) {
            this.heardSpeech = true;
            this.onSpeechStart?.();
          }
          silenceStartedAt = null;
        } else if (this.heardSpeech) {
          if (!silenceStartedAt) silenceStartedAt = now;
          if (now - silenceStartedAt > 1250) {
            this.stop().then((blob) => this.onAutoStop?.(blob));
            return;
          }
        } else if (this.patientMode && !this.rolling && now - cycleStartedAt > 10000) {
          this.rolling = true;
          cycleStartedAt = now;
          const prevRec = this.mediaRecorder;
          if (prevRec && prevRec.state !== 'inactive') {
            prevRec.onstop = () => {
              if (!this.stopped) {
                this._createRecorder();
              }
              this.rolling = false;
            };
            prevRec.stop();
          } else {
            this.rolling = false;
          }
        }
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    } catch {
      // AudioContext fallback
    }
  }

  stop() {
    if (this.stopped) return Promise.resolve(null);
    this.stopped = true;
    if (this.rafId) cancelAnimationFrame(this.rafId);

    return new Promise((resolve) => {
      if (!this.mediaRecorder || this.mediaRecorder.state === 'inactive') {
        this._cleanup();
        resolve(null);
        return;
      }
      this.mediaRecorder.onstop = () => {
        const blob = new Blob(this.chunks, {
          type: this.mediaRecorder?.mimeType || 'audio/webm',
        });
        this._cleanup();
        resolve(blob);
      };
      this.mediaRecorder.stop();
    });
  }

  _cleanup() {
    this.audioCtx?.close().catch(() => {});
    this.audioCtx = null;
  }
}
