/**
 * Simple energy-based Voice Activity Detection for browser MediaStreams.
 * Emits speech start/end for push-to-talk-less continuous listening.
 */

export type VadCallbacks = {
  onSpeechStart?: () => void;
  onSpeechEnd?: (blob: Blob) => void;
};

export class SimpleVadRecorder {
  private stream: MediaStream | null = null;
  private audioContext: AudioContext | null = null;
  private processor: ScriptProcessorNode | null = null;
  private sink: GainNode | null = null;
  private mediaRecorder: MediaRecorder | null = null;
  private chunks: BlobPart[] = [];
  private speaking = false;
  private silenceMs = 0;
  private speechMs = 0;
  private readonly silenceThreshold = 0.015;
  private readonly endSilenceMs = 900;
  private readonly minSpeechMs = 350;
  private callbacks: VadCallbacks;
  private enabled = false;

  constructor(callbacks: VadCallbacks = {}) {
    this.callbacks = callbacks;
  }

  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    this.audioContext = new AudioContext();
    const source = this.audioContext.createMediaStreamSource(this.stream);
    this.processor = this.audioContext.createScriptProcessor(4096, 1, 1);
    // The processor only runs while its output is connected. Routing it through
    // a zero-gain node keeps the graph alive without echoing the microphone
    // back into the speakers (which also fed the VAD its own output).
    const sink = this.audioContext.createGain();
    sink.gain.value = 0;
    this.sink = sink;
    source.connect(this.processor);
    this.processor.connect(sink);
    sink.connect(this.audioContext.destination);

    this.mediaRecorder = new MediaRecorder(this.stream, {
      mimeType: MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm",
    });
    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    this.mediaRecorder.onstop = () => {
      if (this.chunks.length) {
        const blob = new Blob(this.chunks, { type: "audio/webm" });
        this.chunks = [];
        this.callbacks.onSpeechEnd?.(blob);
      }
    };

    this.enabled = true;
    this.processor.onaudioprocess = (event) => {
      if (!this.enabled) return;
      const input = event.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
      const rms = Math.sqrt(sum / input.length);
      const frameMs = (input.length / this.audioContext!.sampleRate) * 1000;

      if (rms > this.silenceThreshold) {
        this.silenceMs = 0;
        this.speechMs += frameMs;
        if (!this.speaking && this.speechMs > this.minSpeechMs) {
          this.speaking = true;
          this.chunks = [];
          this.mediaRecorder?.start(100);
          this.callbacks.onSpeechStart?.();
        }
      } else if (this.speaking) {
        this.silenceMs += frameMs;
        if (this.silenceMs >= this.endSilenceMs) {
          this.speaking = false;
          this.speechMs = 0;
          this.silenceMs = 0;
          if (this.mediaRecorder?.state === "recording") this.mediaRecorder.stop();
        }
      } else {
        this.speechMs = 0;
      }
    };
  }

  stop() {
    this.enabled = false;
    if (this.mediaRecorder?.state === "recording") this.mediaRecorder.stop();
    this.processor?.disconnect();
    this.sink?.disconnect();
    this.sink = null;
    this.audioContext?.close();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.speaking = false;
  }

  /** Manual push-to-talk helpers */
  async startManual() {
    if (!this.stream) {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }
    this.chunks = [];
    this.mediaRecorder = new MediaRecorder(this.stream, {
      mimeType: MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm",
    });
    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    this.mediaRecorder.onstop = () => {
      const blob = new Blob(this.chunks, { type: "audio/webm" });
      this.chunks = [];
      this.callbacks.onSpeechEnd?.(blob);
    };
    this.mediaRecorder.start();
  }

  stopManual() {
    if (this.mediaRecorder?.state === "recording") this.mediaRecorder.stop();
  }
}

export function playBase64Audio(
  base64: string,
  format = "mp3",
  onError?: () => void
): HTMLAudioElement {
  const audio = new Audio(`data:audio/${format};base64,${base64}`);
  void audio.play().catch(() => onError?.());
  return audio;
}
