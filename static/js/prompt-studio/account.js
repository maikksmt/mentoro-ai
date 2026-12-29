// Optional storage in the account of a signed-in user.
//
// This is the only module that sends anything, and only to the one address the
// page allows after the user switched the storage on (views.py, account.py).
// Signing in is enough to open the projects. Who wants more chooses an extra
// password: then the browser seals each project before it is sent, and neither
// the server nor anybody who has its data can read it.
//
// The interface is that of storage.js, so that the page can treat both alike.

import { createSeal, isBox, isDamage, ITERATIONS, ITERATIONS_ALLOWED, newSalt } from './seal.js';
import { fromFile, toFile } from './transfer.js';

const CHECK = 'mentoroai-prompt-studio-account';
const TIMEOUT = 30_000;

/** What the server refused, as `reason`. */
class Refusal extends Error {
    constructor(reason) {
        super(reason);
        this.reason = reason;
    }
}

function isLock(lock) {
    const [least, most] = ITERATIONS_ALLOWED;
    return typeof lock?.id === 'string' && typeof lock.salt === 'string' && isBox(lock.check)
        && Number.isInteger(lock.iterations) && lock.iterations >= least && lock.iterations <= most;
}

/** `place` says where: `{ url, token }` from the page. */
export function createAccountStorage({ url, token }, {
    request = (...args) => globalThis.fetch(...args), iterations = ITERATIONS, subtle = globalThis.crypto?.subtle,
} = {}) {
    const { seal, open, deriveKey } = createSeal(subtle);
    // `{ key, id }` while the extra password is known.
    let session = null;
    let lock = null;
    // Revision of each project as this page last saw it. Deleted ones stay in it.
    const seen = new Map();
    let entries = new Map();
    let view = { state: 'offline', count: 0, projects: [], locked: false, unprotected: 0 };
    let queue = Promise.resolve();

    async function call(method, path = '', body = undefined) {
        let response;
        try {
            response = await request(url + path, {
                method, credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(TIMEOUT),
                headers: { 'X-CSRFToken': token, ...(body ? { 'Content-Type': 'application/json' } : {}) },
                body: body && JSON.stringify(body),
            });
        } catch {
            throw new Refusal('offline');
        }
        if (response.status === 204) return null;
        const answer = await response.json().catch(() => null);
        if (response.ok && answer) return answer;
        if (answer?.reason) throw new Refusal(answer.reason);
        // Without a reason it was not our view: signed in anew elsewhere, a limit of the web server, or an error.
        throw new Refusal({ 401: 'signedout', 403: 'signedout', 413: 'toolarge' }[response.status] ?? 'offline');
    }

    /** One after the other. */
    function exclusive(work) {
        const result = queue.then(work).catch((error) => {
            if (error instanceof Refusal) return { ok: false, reason: error.reason };
            return { ok: false, reason: isDamage(error) ? 'damaged' : 'offline' };
        });
        queue = result;
        return result;
    }

    const placeOf = (part, id, lockId) => `${part}|${lockId}|${id}`;

    async function describe({ id, revision, updated, name, mode, sealed, damaged }) {
        let head = damaged ? null : { name, mode };
        if (sealed) {
            if (!session) return null;
            head = await open(session.key, sealed, placeOf('summary', id, session.id)).catch(() => null);
        }
        const shared = { id, revision, updated: String(updated ?? ''), sealed: Boolean(sealed) };
        return head ? { ...shared, name: String(head.name ?? ''), mode: head.mode === 'improve' ? 'improve' : 'create' }
            : { ...shared, name: '', mode: 'create', damaged: true };
    }

    async function look() {
        let answer;
        try {
            answer = await call('GET');
        } catch (error) {
            if (!(error instanceof Refusal)) throw error;
            // What was known stays on the screen while the connection is gone.
            if (error.reason === 'offline') view = { ...view, state: 'offline' };
            else {
                entries = new Map();
                view = { state: error.reason, count: 0, projects: [], locked: false, unprotected: 0 };
            }
            return;
        }
        lock = answer.lock;
        if (session && session.id !== lock?.id) session = null;
        const known = await Promise.all(answer.projects.map(describe));
        entries = new Map(answer.projects.map(({ id }, index) => [id, known[index]]));
        const projects = known.filter(Boolean);
        view = {
            state: lock && !session ? 'locked' : 'open', count: answer.projects.length, projects,
            locked: Boolean(lock), unprotected: lock ? answer.projects.filter(({ sealed }) => !sealed).length : 0,
        };
    }

    async function send(project, { again = false, key = session, unprotected = false } = {}) {
        const file = toFile(project);
        const content = key ? {
            sealed: await seal(key.key, file, placeOf('content', project.id, key.id)),
            summary: await seal(key.key, { name: project.name, mode: project.mode }, placeOf('summary', project.id, key.id)),
            lock: key.id,
        } : file;
        const { revision } = await call('PUT', `${project.id}/`, { previous: seen.get(project.id) ?? null, again, unprotected, content });
        seen.set(project.id, revision);
    }

    async function fetchProject(id) {
        const { revision, content } = await call('GET', `${id}/`);
        let file = content;
        if (content.sealed) {
            if (!session) throw new Refusal('locked');
            file = await open(session.key, content.sealed, placeOf('content', id, session.id));
        }
        // Checked like an imported file.
        const project = { ...fromFile(file), id };
        seen.set(id, revision);
        return project;
    }

    /** Store every project that is not yet in the wanted form again. Stops at the first problem. */
    async function convert(wanted) {
        await look();
        for (const [id, entry] of entries) {
            if (entry?.damaged || entry?.sealed === wanted) continue;
            const known = seen.get(id);
            const project = await fetchProject(id);
            const current = seen.get(id) === known;
            await send(project, wanted ? {} : { key: null, unprotected: true });
            // This page may have an older state open. Its next save must still meet the conflict.
            if (!current) {
                if (known) seen.set(id, known);
                else seen.delete(id);
            }
        }
    }

    return {
        /**
         * `{ state, count, projects, locked, unprotected }`. `state`: open ·
         * locked · offline · signedout · off. `locked`: there is an extra
         * password. `unprotected`: how many projects it does not cover yet.
         */
        get view() { return view; },

        async refresh() {
            await exclusive(look);
            return view;
        },

        has: (id) => entries.has(id),

        /** With the extra password. `reason`: password · damaged · offline … */
        unlock(password) {
            return exclusive(async () => {
                await look();
                if (view.state === 'open') return { ok: true };
                if (view.state !== 'locked') return { ok: false, reason: view.state };
                if (!isLock(lock)) return { ok: false, reason: 'damaged' };
                const key = await deriveKey(password, lock.salt, lock.iterations);
                if (await open(key, lock.check, placeOf('check', '', lock.id)).catch(() => null) !== CHECK) return { ok: false, reason: 'password' };
                session = { key, id: lock.id };
                await look();
                return { ok: true };
            });
        },

        /** Choose the extra password and seal what is already there. */
        protect(password) {
            return exclusive(async () => {
                const id = globalThis.crypto.randomUUID();
                const salt = newSalt();
                const key = await deriveKey(password, salt, iterations);
                await call('PUT', 'lock/', { id, salt, iterations, check: await seal(key, CHECK, placeOf('check', '', id)) });
                session = { key, id };
                try {
                    await convert(true);
                } finally {
                    await look();
                }
                return { ok: true };
            });
        },

        /** Seal what was left over when `protect` was interrupted. */
        protectRest() {
            return exclusive(async () => {
                if (!session) return { ok: false, reason: 'locked' };
                try {
                    await convert(true);
                } finally {
                    await look();
                }
                return { ok: true };
            });
        },

        /** Back to signing in only. */
        unprotect() {
            return exclusive(async () => {
                if (!session) return { ok: false, reason: 'locked' };
                try {
                    await convert(false);
                    await call('DELETE', 'lock/');
                } finally {
                    await look();
                }
                return { ok: true };
            });
        },

        load(id) {
            return exclusive(async () => ({ ok: true, project: await fetchProject(id) }));
        },

        /**
         * `{ ok }`, or a `reason`: locked · conflict · deleted · limit · full ·
         * toolarge · signedout · off · offline. A conflict overwrites nothing.
         */
        save(project, { again = false } = {}) {
            return exclusive(async () => {
                if (view.state === 'locked') return { ok: false, reason: 'locked' };
                await send(project, { again });
                await look();
                return { ok: true };
            });
        },

        remove(id) {
            return exclusive(async () => {
                await call('DELETE', `${id}/`);
                await look();
                return { ok: true };
            });
        },

        /** Everything in the account, with the extra password. */
        clear() {
            return exclusive(async () => {
                await call('DELETE');
                session = null;
                await look();
                return { ok: true };
            });
        },
    };
}
