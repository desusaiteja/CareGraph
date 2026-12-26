// Turns microphone audio into the 16 kHz, 16-bit chunks the voice model expects.
const TARGET_RATE = 16000;
const CHUNK = 640;  // 40 ms

class MicProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        this.step = sampleRate / TARGET_RATE;
        this.position = 0;  // where the next output sample falls, in input samples
        this.sum = 0;
        this.count = 0;
        this.chunk = new Int16Array(CHUNK);
        this.filled = 0;
        this.energy = 0;
    }

    process([input]) {
        const samples = input[0];
        if (!samples) return true;
        for (const sample of samples) {
            // Averaging the samples in each step keeps high frequencies from turning into noise.
            this.sum += sample;
            this.count += 1;
            this.position += 1;
            if (this.position < this.step) continue;
            this.position -= this.step;
            const value = Math.max(-1, Math.min(1, this.sum / this.count));
            this.sum = this.count = 0;
            this.chunk[this.filled++] = value * 32767;
            this.energy += value * value;
            if (this.filled === CHUNK) {
                this.port.postMessage({ audio: this.chunk.buffer, level: Math.sqrt(this.energy / CHUNK) }, [this.chunk.buffer]);
                this.chunk = new Int16Array(CHUNK);
                this.filled = this.energy = 0;
            }
        }
        return true;
    }
}
registerProcessor('mic-processor', MicProcessor);
