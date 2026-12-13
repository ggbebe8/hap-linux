// Pure gesture state machine; coordinates are GNOME logical screen pixels.
export class Gestures {
    constructor(output) {
        this.out = output; this.pointerSensitivity = 1.3; this.scrollSensitivity = 1.0; this.reset();
    }
    reset() {
        if (this.drag) this.out('button', 1, false);
        this.contacts = new Map(); this.drag = false; this.multi = false;
        this.lastTap = -Infinity; this.blocked = false;
    }
    feed(kind, id, x, y, t) {
        if (kind === 'cancel') { this.reset(); return; }
        if (kind === 'begin') {
            const first = this.contacts.size === 0;
            if (first) { this.multi = false; this.blocked = false; }
            const p = {x, y, sx: x, sy: y, t, moved: false};
            this.contacts.set(id, p);
            if (first && t - this.lastTap < 320) {
                this.drag = true; this.out('button', 1, true);
            }
            if (this.contacts.size >= 2) {
                this.multi = true; this.lastTap = -Infinity;
                if (this.drag) { this.out('button', 1, false); this.drag = false; }
            }
            if (this.contacts.size > 2) this.blocked = true;
            return;
        }
        const p = this.contacts.get(id);
        if (!p) return;
        const dx = x - p.x, dy = y - p.y;
        p.x = x; p.y = y;
        if (Math.hypot(x - p.sx, y - p.sy) > 10) p.moved = true;
        if (kind === 'update' && !this.blocked) {
            if (this.contacts.size === 1 && !this.multi)
                this.out('motion', dx * this.pointerSensitivity, dy * this.pointerSensitivity);
            else if (this.contacts.size === 2)
                this.out('scroll', -dy / 2 * this.scrollSensitivity); // mean finger displacement, vertical only
        }
        if (kind !== 'end') return;
        const tap = !p.moved && t - p.t < 250;
        if (!this.blocked && this.contacts.size === 2 && tap &&
            [...this.contacts.values()].every(q => !q.moved)) {
            // A stationary first finger + a second finger tap is a right click.
            this.out('click', 3); this.blocked = true;
        }
        this.contacts.delete(id);
        if (this.contacts.size === 0) {
            if (this.drag) {
                this.out('button', 1, false); this.drag = false;
                this.lastTap = -Infinity;
            } else if (!this.multi && !this.blocked && tap) {
                this.out('click', 1); this.lastTap = t;
            } else this.lastTap = -Infinity;
        }
    }
}
