// Optional storage on this device, encrypted.
//
// `localStorage` belongs to the whole website: every page of it, and every
// script those pages load, can read it. So only ciphertext goes there. The key
// comes from a password the visitor chooses; it exists in the memory of this
// page only and is never stored, not even as "remember me".
//
// Nothing here runs by itself: a project is stored only after the visitor
// switched it on for that project. Everything lies under one entry, so "delete
// all" really deletes all. docs/PROMPT_STUDIO.md explains the choice.

import { ImportError, fromFile, toFile } from './transfer.js';

export const STORAGE_KEY = 'mentoroai-prompt-studio';
export const PASSWORD_LENGTH = 12;
const VERSION = 2;
const MAX_PROJECTS = 50;
// PBKDF2-SHA-256. The number is stored, so that it can grow later.
const ITERATIONS = 600_000;
const ITERATIONS_ALLOWED = [100_000, 10_000_000];

const encoder = new TextEncoder();
const decoder = new TextDecoder();

function toBase64(bytes) {
    let binary = '';
    for (let start = 0; start < bytes.length; start += 0x8000) binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
    return btoa(binary);
}

const fromBase64 = (text) => Uint8Array.from(atob(text), (character) => character.charCodeAt(0));

const through = async (bytes, stream) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());

const isBox = (box) => typeof box?.iv === 'string' && typeof box.data === 'string';

/** The stored data, `null` if there is none, or `false` if it is not ours or damaged. */
function parse(raw) {
    if (raw === null) return null;
    try {
        const vault = JSON.parse(raw);
        const [least, most] = ITERATIONS_ALLOWED;
        return vault.version === VERSION && typeof vault.salt === 'string' && isBox(vault.check) && Array.isArray(vault.projects)
            && Number.isInteger(vault.iterations) && vault.iterations >= least && vault.iterations <= most
            && vault.projects.every((entry) => typeof entry?.id === 'string' && typeof entry.revision === 'string') ? vault : false;
    } catch {
        return false;
    }
}

const failure = (error) => ({ ok: false, reason: error?.name === 'QuotaExceededError' ? 'full' : 'unavailable' });

/** `backend` is a function, because even touching `localStorage` can throw. */
export function createStorage(backend = () => globalThis.localStorage, {
    now = () => new Date().toISOString(), iterations = ITERATIONS, subtle = globalThis.crypto?.subtle, locks = globalThis.navigator?.locks,
} = {}) {
    // `{ key, salt, iterations, check }` while the password is known.
    let session = null;
    // Revision of each project as this tab last saw it. Deleted ones stay in
    // it: that is how a late save knows not to bring them back.
    const seen = new Map();
    // What the interface shows, as of the last look.
    let view = { state: 'empty', count: 0, projects: [] };
    let heads = new Map();
    let queue = Promise.resolve();

    /** One after the other, in this tab and, where the browser can do it, across tabs. */
    function exclusive(work) {
        // Caught inside the lock: Firefox reports a failing callback even if its request is caught.
        const guarded = () => work().catch(failure);
        const result = queue.then(() => (locks ? locks.request(STORAGE_KEY, guarded) : guarded())).catch(failure);
        queue = result;
        return result;
    }

    const read = () => parse(backend().getItem(STORAGE_KEY));

    function write(vault, projects) {
        if (projects.length) backend().setItem(STORAGE_KEY, JSON.stringify({ ...vault, projects }));
        else backend().removeItem(STORAGE_KEY);
    }

    // `place` binds a box to where it lies, so that nobody can exchange two of them.
    async function seal(key, value, place) {
        const iv = globalThis.crypto.getRandomValues(new Uint8Array(12));
        const packed = typeof CompressionStream === 'function';
        const plain = encoder.encode(JSON.stringify(value));
        const bytes = packed ? await through(plain, new CompressionStream('gzip')) : plain;
        const additionalData = encoder.encode(`${place}|${packed}`);
        const data = await subtle.encrypt({ name: 'AES-GCM', iv, additionalData }, key, bytes);
        return { iv: toBase64(iv), data: toBase64(new Uint8Array(data)), packed };
    }

    async function open(key, box, place) {
        const packed = box.packed === true;
        const plain = new Uint8Array(await subtle.decrypt(
            { name: 'AES-GCM', iv: fromBase64(box.iv), additionalData: encoder.encode(`${place}|${packed}`) }, key, fromBase64(box.data),
        ));
        return JSON.parse(decoder.decode(packed ? await through(plain, new DecompressionStream('gzip')) : plain));
    }

    const placeOf = (part, { id, revision }) => `${part}|${id}|${revision}`;

    async function deriveKey(password, salt, rounds) {
        const material = await subtle.importKey('raw', encoder.encode(password.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
        return subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: fromBase64(salt), iterations: rounds }, material,
            { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
    }

    async function look() {
        let vault;
        try {
            vault = read();
        } catch {
            view = { state: 'unavailable', count: 0, projects: [] };
            return;
        }
        // Another tab deleted everything and began anew with another password.
        if (vault && session && vault.salt !== session.salt) session = null;
        if (!vault || !session) {
            heads = new Map();
            view = { state: vault === false ? 'damaged' : vault ? 'locked' : session ? 'open' : 'empty', count: vault ? vault.projects.length : 0, projects: [] };
            return;
        }
        const { key } = session;
        const next = new Map();
        for (const entry of vault.projects) {
            const known = heads.get(entry.id);
            const head = known?.revision === entry.revision ? known.head
                : await open(key, entry.head, placeOf('head', entry)).catch(() => null);
            next.set(entry.id, { revision: entry.revision, head });
        }
        heads = next;
        const projects = [...next].map(([id, { head }]) => (head
            ? { id, name: String(head.name ?? ''), mode: head.mode === 'improve' ? 'improve' : 'create', updated: String(head.updated ?? '') }
            : { id, name: '', mode: 'create', updated: '', damaged: true }));
        view = { state: 'open', count: projects.length, projects: projects.sort((one, other) => other.updated.localeCompare(one.updated)) };
    }

    return {
        available() {
            const probe = `${STORAGE_KEY}-test`;
            try {
                backend().setItem(probe, '1');
                backend().removeItem(probe);
                return Boolean(subtle);
            } catch {
                return false;
            }
        },

        /**
         * `{ state, count, projects }`. `state`: empty · locked · open ·
         * damaged · unavailable. `projects`, newest first, only when open.
         */
        get view() { return view; },

        /** Look again, for example after another tab changed something. */
        async refresh() {
            await exclusive(look);
            return view;
        },

        /** Open what is stored, or choose the password if nothing is. `reason`: password · damaged · unavailable. */
        unlock(password) {
            return exclusive(async () => {
                const vault = read();
                if (vault === false) return { ok: false, reason: 'damaged' };
                const salt = vault ? vault.salt : toBase64(globalThis.crypto.getRandomValues(new Uint8Array(16)));
                const rounds = vault ? vault.iterations : iterations;
                const key = await deriveKey(password, salt, rounds);
                let check = vault?.check;
                if (!vault) check = await seal(key, STORAGE_KEY, 'check');
                else if (await open(key, check, 'check').catch(() => null) !== STORAGE_KEY) return { ok: false, reason: 'password' };
                session = { key, salt, iterations: rounds, check };
                heads = new Map();
                await look();
                return { ok: true };
            });
        },

        /** Whether the project is still there, as of the last look. */
        has: (id) => heads.has(id),

        /** `{ ok, project }`, or a `reason`: locked · deleted · damaged · unavailable. Checked like an imported file. */
        load(id) {
            return exclusive(async () => {
                if (!session) return { ok: false, reason: 'locked' };
                const entry = (read() || { projects: [] }).projects.find((candidate) => candidate.id === id);
                if (!entry) return { ok: false, reason: 'deleted' };
                let project;
                try {
                    project = { ...fromFile(await open(session.key, entry.body, placeOf('body', entry))), id };
                } catch (error) {
                    if (error instanceof ImportError || error instanceof TypeError || error instanceof SyntaxError || error?.name === 'OperationError'
                        || error?.name === 'InvalidCharacterError') return { ok: false, reason: 'damaged' };
                    throw error;
                }
                seen.set(id, entry.revision);
                return { ok: true, project };
            });
        },

        /**
         * `{ ok }`, or a `reason`: locked · conflict (another tab stored a
         * newer state) · deleted (here or in another tab) · limit · full ·
         * damaged · unavailable. A conflict overwrites nothing. What was
         * deleted comes back only with `again`: the visitor asked for it.
         */
        save(project, { again = false } = {}) {
            return exclusive(async () => {
                if (!session) return { ok: false, reason: 'locked' };
                const { key, ...rest } = session;
                const entry = { id: project.id, revision: globalThis.crypto.randomUUID() };
                const head = { name: project.name, mode: project.mode, updated: now() };
                entry.head = await seal(key, head, placeOf('head', entry));
                entry.body = await seal(key, toFile(project), placeOf('body', entry));
                // From here to `write` without a pause: nothing comes in between.
                const vault = read();
                if (vault === false) return { ok: false, reason: 'damaged' };
                const known = seen.has(project.id) && !again;
                if (vault && vault.salt !== rest.salt) {
                    await look();
                    return { ok: false, reason: known ? 'deleted' : 'locked' };
                }
                const projects = vault ? vault.projects : [];
                const index = projects.findIndex(({ id }) => id === project.id);
                if (index === -1 && known) return { ok: false, reason: 'deleted' };
                if (index !== -1 && projects[index].revision !== seen.get(project.id)) return { ok: false, reason: 'conflict' };
                if (index === -1 && projects.length >= MAX_PROJECTS) return { ok: false, reason: 'limit' };
                write(vault || { version: VERSION, ...rest },
                    index === -1 ? [...projects, entry] : projects.map((other, position) => (position === index ? entry : other)));
                seen.set(project.id, entry.revision);
                heads.set(project.id, { revision: entry.revision, head });
                await look();
                return { ok: true };
            });
        },

        /** `{ ok }` only when the project is really gone. */
        remove(id) {
            return exclusive(async () => {
                const vault = read();
                if (vault === false) return { ok: false, reason: 'damaged' };
                if (vault) write(vault, vault.projects.filter((entry) => entry.id !== id));
                const gone = !(read() || { projects: [] }).projects.some((entry) => entry.id === id);
                await look();
                return gone ? { ok: true } : { ok: false, reason: 'unavailable' };
            });
        },

        /** Everything, also what cannot be read. The next project gets a new password. */
        clear() {
            return exclusive(async () => {
                backend().removeItem(STORAGE_KEY);
                if (backend().getItem(STORAGE_KEY) !== null) return { ok: false, reason: 'unavailable' };
                session = null;
                await look();
                return { ok: true };
            });
        },
    };
}
