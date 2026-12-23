/*
 * Task 1839 (fitcrew) — the chime of a new message in the app.
 *
 * Synthesised with the Web Audio API at play time (two short sine notes
 * with a soft attack and decay): no audio file ships with the kit. The
 * browsers' autoplay rules allow sound only after the user has interacted
 * with the page (a tap, a click, a key), so ``unlock()`` runs on the first
 * interaction (pk_chat_bubble.js) and creates / resumes the audio context
 * there (iOS Safari requires it inside the gesture); before it, ``play()``
 * does nothing. Every failure is silent.
 */
const NOTES = [
    // [frequency (Hz), start (s), length (s)]: A5 then E6.
    [880, 0, 0.16],
    [1318.5, 0.12, 0.28],
];
const PEAK = 0.18;
const SOFT_PEAK = 0.06;

export const pkChatChime = {
    ctx: null,
    unlocked: false,

    /** Called from a user gesture: sound may play from now on. */
    unlock() {
        this.unlocked = true;
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) {
                return;
            }
            this.ctx = this.ctx || new AudioCtx();
            if (this.ctx.state === "suspended") {
                Promise.resolve(this.ctx.resume()).catch(() => {});
            }
        } catch {
            this.ctx = null;
        }
    },

    /** Play the chime (``soft``: quieter, for the conversation on screen).
     * Returns true when it was started. */
    play({ soft = false } = {}) {
        if (!this.unlocked || !this.ctx) {
            return false;
        }
        try {
            const ctx = this.ctx;
            const now = ctx.currentTime;
            const peak = soft ? SOFT_PEAK : PEAK;
            for (const [freq, start, length] of NOTES) {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "sine";
                osc.frequency.value = freq;
                gain.gain.setValueAtTime(0.0001, now + start);
                gain.gain.exponentialRampToValueAtTime(peak, now + start + 0.015);
                gain.gain.exponentialRampToValueAtTime(0.0001, now + start + length);
                osc.connect(gain).connect(ctx.destination);
                osc.start(now + start);
                osc.stop(now + start + length + 0.02);
            }
            return true;
        } catch {
            return false;
        }
    },
};
