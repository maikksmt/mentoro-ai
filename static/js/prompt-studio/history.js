// Undo and redo.

const LIMIT = 200;
const PAUSE = 1_000;

/**
 * `tag` names what is being changed. Quick changes with the same tag - typing
 * in one field - are one step.
 */
export function createHistory(initial, { now = () => Date.now() } = {}) {
    let past = [];
    let future = [];
    let present = initial;
    let lastTag = null;
    let lastTime = 0;

    return {
        get current() { return present; },
        get canUndo() { return past.length > 0; },
        get canRedo() { return future.length > 0; },
        push(next, tag = null) {
            if (next === present) return;
            const time = now();
            if (!(tag !== null && tag === lastTag && time - lastTime < PAUSE)) {
                past = [...past, present].slice(-LIMIT);
            }
            present = next;
            future = [];
            lastTag = tag;
            lastTime = time;
        },
        /** Change every state at once, which is no step of its own. */
        rewrite(change) {
            past = past.map(change);
            future = future.map(change);
            present = change(present);
        },
        undo() {
            if (past.length) {
                future = [present, ...future];
                present = past.at(-1);
                past = past.slice(0, -1);
                lastTag = null;
            }
            return present;
        },
        redo() {
            if (future.length) {
                past = [...past, present];
                [present, ...future] = future;
                lastTag = null;
            }
            return present;
        },
    };
}
