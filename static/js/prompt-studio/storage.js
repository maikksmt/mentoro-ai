// Optional storage on this device.
//
// Nothing here runs by itself: a project is stored only after the visitor
// switched it on for that project. Everything lies under one key, so "delete
// all" really deletes all.

import { fromFile, toFile } from './transfer.js';

export const STORAGE_KEY = 'mentoroai-prompt-studio';
const MAX_PROJECTS = 50;

/** `backend` is a function, because even touching `localStorage` can throw. */
export function createStorage(backend = () => globalThis.localStorage, { now = () => new Date().toISOString() } = {}) {
    // Revision of each project as this tab last saw it.
    const seen = new Map();

    function read() {
        const raw = backend().getItem(STORAGE_KEY);
        if (raw === null) return [];
        let data;
        try {
            data = JSON.parse(raw);
        } catch {
            return [];
        }
        return Array.isArray(data?.projects)
            ? data.projects.filter((entry) => typeof entry?.id === 'string' && typeof entry.file === 'object') : [];
    }

    function write(projects) {
        if (projects.length) backend().setItem(STORAGE_KEY, JSON.stringify({ version: 1, projects }));
        else backend().removeItem(STORAGE_KEY);
    }

    return {
        available() {
            const probe = `${STORAGE_KEY}-test`;
            try {
                backend().setItem(probe, '1');
                backend().removeItem(probe);
                return true;
            } catch {
                return false;
            }
        },

        /** `{ id, name, mode, updated }`, newest first. */
        list() {
            try {
                return read().map(({ id, updated, file }) => ({
                    id, updated, name: String(file.project?.name ?? ''), mode: file.project?.mode === 'improve' ? 'improve' : 'create',
                })).sort((one, other) => String(other.updated).localeCompare(String(one.updated)));
            } catch {
                return [];
            }
        },

        /** Stored data is checked like an imported file: other scripts or people may have changed it. */
        load(id) {
            const entry = read().find((candidate) => candidate.id === id);
            if (!entry) return null;
            const project = { ...fromFile(entry.file), id };
            seen.set(id, entry.revision);
            return project;
        },

        /**
         * `{ ok }`, or a `reason`: conflict (another tab stored a newer state) ·
         * deleted (in another tab) · limit · full · unavailable. A conflict
         * overwrites nothing, and what was deleted does not come back by itself.
         */
        save(project) {
            try {
                const projects = read();
                const index = projects.findIndex(({ id }) => id === project.id);
                if (index === -1 && seen.has(project.id)) return { ok: false, reason: 'deleted' };
                if (index !== -1 && projects[index].revision !== seen.get(project.id)) return { ok: false, reason: 'conflict' };
                if (index === -1 && projects.length >= MAX_PROJECTS) return { ok: false, reason: 'limit' };
                const entry = { id: project.id, revision: crypto.randomUUID(), updated: now(), file: toFile(project) };
                write(index === -1 ? [...projects, entry] : projects.map((other, position) => (position === index ? entry : other)));
                seen.set(project.id, entry.revision);
                return { ok: true };
            } catch (error) {
                return { ok: false, reason: error?.name === 'QuotaExceededError' ? 'full' : 'unavailable' };
            }
        },

        remove(id) {
            try {
                write(read().filter((entry) => entry.id !== id));
                seen.delete(id);
                return true;
            } catch {
                return false;
            }
        },

        clear() {
            try {
                backend().removeItem(STORAGE_KEY);
                seen.clear();
                return true;
            } catch {
                return false;
            }
        },
    };
}
