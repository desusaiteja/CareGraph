// One live voice call with Gemini Live, straight from the browser.
// The agent's instructions, voice and limits are locked into the single-use pass in the
// URL, so nothing here can change them.

const VOICE_RATE = 24000;
const LAST_WORDS_SECONDS = 25;

const toBase64 = buffer => btoa(String.fromCharCode(...new Uint8Array(buffer)));

function toSamples(base64) {
    const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0));
    const pcm = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
    return Float32Array.from(pcm, value => value / 32768);
}

/**
 * Events: "connected", "turns" (transcript changed), "speaking" (detail: boolean),
 * "level" (detail: 0..1 microphone loudness), "ended" (detail: reason).
 */
export class LiveCall extends EventTarget {
    turns = [];
    #socket; #context; #output; #mic; #timers = [];
    #sources = new Set();
    #playUntil = 0;
    #agentTurnOpen = false;
    #hangingUp = false;
    #ended = false;

    /** Call from a click handler: browsers only allow sound to start from one. */
    constructor() {
        super();
        this.#context = new AudioContext();
        this.#output = this.#context.createGain();
        this.#output.connect(this.#context.destination);
        this.#context.resume();
    }

    /** Ask for the microphone. Resolves to false if there isn't one or it was refused. */
    async useMicrophone() {
        try {
            this.#mic = await navigator.mediaDevices.getUserMedia({
                audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
            });
            return true;
        } catch {
            return false;
        }
    }

    connect({ url, model, max_seconds: maxSeconds }) {
        this.#socket = new WebSocket(url);
        this.#socket.binaryType = 'arraybuffer';
        this.#socket.onopen = () => this.#send({ setup: { model } });
        this.#socket.onmessage = event => {
            const text = typeof event.data === 'string' ? event.data : new TextDecoder().decode(event.data);
            this.#receive(JSON.parse(text), maxSeconds);
        };
        this.#socket.onclose = event => {
            if (event.code !== 1000) console.warn('Call closed', event.code, event.reason);
            this.end(this.turns.length ? 'closed' : 'failed');
        };
        this.#after(15, () => { if (!this.turns.length) this.end('failed'); });
    }

    say(text) {
        this.#stopPlayback();
        this.#agentTurnOpen = false;
        this.turns.push({ role: 'senior', text });
        this.#emit('turns');
        this.#send({ realtimeInput: { text } });
    }

    setMuted(muted) {
        for (const track of this.#mic?.getAudioTracks() ?? []) track.enabled = !muted;
    }

    setVolume(on) {
        this.#output.gain.value = on ? 1 : 0;
    }

    end(reason = 'hung-up') {
        if (this.#ended) return;
        this.#ended = true;
        this.#timers.forEach(clearTimeout);
        this.#stopPlayback();
        this.#mic?.getTracks().forEach(track => track.stop());
        if (this.#socket && this.#socket.readyState <= WebSocket.OPEN) this.#socket.close(1000);
        this.#context.close();
        this.#emit('ended', reason);
    }

    // ── Incoming ──

    #receive(message, maxSeconds) {
        if (this.#ended) return;
        if (message.setupComplete) this.#start(maxSeconds);
        if (message.toolCall?.functionCalls?.some(call => call.name === 'end_call')) this.#hangUpAfterGoodbye();
        const content = message.serverContent;
        if (!content) return;
        if (content.interrupted) {
            this.#stopPlayback();
            this.#agentTurnOpen = false;
        }
        for (const part of content.modelTurn?.parts ?? []) {
            if (part.inlineData?.data) this.#play(toSamples(part.inlineData.data));
        }
        if (content.inputTranscription?.text) this.#heard(content.inputTranscription.text);
        if (content.outputTranscription?.text) this.#agentSaid(content.outputTranscription.text);
        if (content.turnComplete) this.#agentTurnOpen = false;
    }

    async #start(maxSeconds) {
        this.#emit('connected');
        this.#send({ realtimeInput: { text: '(The phone is answered. Greet them now.)' } });
        this.#after(maxSeconds - LAST_WORDS_SECONDS, () => this.#send({
            realtimeInput: { text: '(The call is almost out of time. Say a short, warm goodbye now, then use end_call.)' },
        }));
        this.#after(maxSeconds, () => this.end('time'));
        if (!this.#mic) return;
        await this.#context.audioWorklet.addModule('/static/mic-worklet.js');
        if (this.#ended) return;
        const worklet = new AudioWorkletNode(this.#context, 'mic-processor', { numberOfOutputs: 0 });
        worklet.port.onmessage = ({ data }) => {
            this.#send({ realtimeInput: { audio: { data: toBase64(data.audio), mimeType: 'audio/pcm;rate=16000' } } });
            this.#emit('level', Math.min(1, data.level * 6));
        };
        this.#context.createMediaStreamSource(this.#mic).connect(worklet);
    }

    // The senior's words can arrive just after the agent starts replying to them. While
    // the reply is still open, they belong to the turn before it.
    #heard(text) {
        const last = this.turns.length - 1;
        if (this.#agentTurnOpen && this.turns[last]?.role === 'agent') {
            if (this.turns[last - 1]?.role === 'senior') this.turns[last - 1].text += text;
            else this.turns.splice(last, 0, { role: 'senior', text });
        } else {
            this.#append('senior', text);
        }
        this.#emit('turns');
    }

    #agentSaid(text) {
        this.#append('agent', text);
        this.#agentTurnOpen = true;
        this.#emit('turns');
    }

    #append(role, text) {
        const last = this.turns.at(-1);
        if (last?.role === role) last.text += text;
        else this.turns.push({ role, text: text.trimStart() });
    }

    #hangUpAfterGoodbye() {
        if (this.#hangingUp) return;
        this.#hangingUp = true;
        const wait = () => {
            const left = this.#playUntil - this.#context.currentTime;
            if (left > 0) this.#after(left + 0.4, wait);
            else this.end('goodbye');
        };
        this.#after(0.8, wait);  // the last of the audio may still be on its way
    }

    // ── Sound ──

    #play(samples) {
        const buffer = this.#context.createBuffer(1, samples.length, VOICE_RATE);
        buffer.copyToChannel(samples, 0);
        const source = this.#context.createBufferSource();
        source.buffer = buffer;
        source.connect(this.#output);
        this.#playUntil = Math.max(this.#playUntil, this.#context.currentTime + 0.05);
        source.start(this.#playUntil);
        this.#playUntil += buffer.duration;
        if (!this.#sources.size) this.#emit('speaking', true);
        this.#sources.add(source);
        source.onended = () => {
            this.#sources.delete(source);
            if (!this.#sources.size) this.#emit('speaking', false);
        };
    }

    #stopPlayback() {
        for (const source of this.#sources) source.stop();
        this.#playUntil = 0;
    }

    // ── Helpers ──

    #send(message) {
        if (this.#socket?.readyState === WebSocket.OPEN) this.#socket.send(JSON.stringify(message));
    }

    #after(seconds, action) {
        this.#timers.push(setTimeout(action, Math.max(0, seconds) * 1000));
    }

    #emit(type, detail) {
        this.dispatchEvent(new CustomEvent(type, { detail }));
    }
}
