import { createProject, setField } from '../../../static/js/prompt-studio/model.js';

/** A project with some fields filled in. */
export const project = (fields = {}, overrides = {}) => Object.entries(fields)
    .reduce((current, [key, value]) => setField(current, key, value), createProject(overrides));

export function memoryStorage({ fail = null } = {}) {
    const data = new Map();
    const guard = () => { if (fail) throw fail; };
    return {
        data,
        getItem(key) { guard(); return data.has(key) ? data.get(key) : null; },
        setItem(key, value) { guard(); data.set(key, String(value)); },
        removeItem(key) { guard(); data.delete(key); },
    };
}
