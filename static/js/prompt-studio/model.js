// The prompt project: the one data structure every other module works with.
//
// Projects are never changed in place. Every function returns a new one, so an
// undo step, a version or a stored copy is just a reference to an older value.

import { EXAMPLES_KEY, FIELD_BY_KEY, FIELDS, SECTION_KEYS } from './fields.js';
import { PROFILE_BY_KEY } from './profiles.js';
import { FAMILY_BY_KEY, MODE_BY_KEY, productOf } from './targets.js';
import { inspectVariables } from './variables.js';

export const PROMPT_LANGUAGES = ['en', 'de'];

/**
 * Upper limits. `text` is what can be typed or pasted into one field. Moving
 * and joining texts can exceed it, so a file is only limited as a whole.
 */
export const LIMITS = {
    text: 200_000,
    line: 500,
    examples: 20,
    sections: 30,
    variables: 60,
    versions: 40,
    tests: 40,
    file: 20_000_000,
};

export const newId = () => globalThis.crypto.randomUUID();

export function createProject(overrides = {}) {
    return {
        id: newId(),
        name: '',
        mode: 'create',
        level: 'basic',
        profile: 'general',
        target: { mode: 'chat', product: '', family: '', model: '', environment: '', environmentName: '' },
        promptLanguage: 'en',
        style: 'structured',
        output: 'markdown',
        fields: {},
        examples: [],
        sections: [],
        order: [],
        off: [],
        variables: [],
        original: '',
        free: null,
        dismissed: [],
        versions: [],
        ...overrides,
    };
}

export const fieldValue = (project, key) => project.fields[key] ?? '';

/** An input of one line would drop the line breaks and join the words around them. */
export const oneLine = (text) => (/[\r\n]/.test(text)
    ? text.split(/[\r\n]+/).map((line) => line.replace(/^\s*[-*•–]\s/, '').trim()).filter(Boolean).join('; ') : text);

export function setField(project, key, value) {
    if (!Object.hasOwn(FIELD_BY_KEY, key)) throw new Error(`Unknown field: ${key}`);
    const fields = { ...project.fields };
    const text = FIELD_BY_KEY[key].kind === 'line' ? oneLine(value) : value;
    if (text === '') delete fields[key];
    else fields[key] = text;
    return { ...project, fields };
}

/** Add text to a field without touching what is there. */
export function appendToField(project, key, text) {
    const current = fieldValue(project, key);
    if (!current.trim()) return setField(project, key, text);
    const separator = FIELD_BY_KEY[key].kind === 'line' ? '; ' : '\n';
    return setField(project, key, current.replace(/\s+$/, '') + separator + text);
}

/** A project that holds nothing a visitor would miss. */
export function isEmpty(project) {
    return !Object.values(project.fields).some((value) => value.trim())
        && !project.examples.some(({ input, output }) => input.trim() || output.trim())
        && !project.sections.some(({ title, text }) => title.trim() || text.trim())
        && !project.variables.length
        && !project.versions.length
        && !project.original
        && project.free === null;
}

/** The mode for an area of use: what area or tool demand, otherwise the present one if it fits there. */
function modeFor(profile, target) {
    if (profile.mode) return profile.mode;
    const { mode } = productOf(target) || {};
    if (mode) return mode;
    return target.mode === 'api' || (target.mode === 'agent' && profile.agents) ? target.mode : 'chat';
}

/**
 * Change the area of use. Nothing is deleted; `unused` names the filled fields
 * the new profile does not offer, so the interface can say so.
 */
export function changeProfile(project, key) {
    const profile = PROFILE_BY_KEY[key];
    if (!profile) throw new Error(`Unknown profile: ${key}`);
    return { ...project, profile: key, target: { ...project.target, mode: modeFor(profile, project.target) } };
}

export function unusedFields(project) {
    const profile = PROFILE_BY_KEY[project.profile];
    const offered = new Set([...profile.basic, ...profile.advanced, 'base']);
    return FIELDS.map((field) => field.key).filter((key) => !offered.has(key) && fieldValue(project, key).trim());
}

/**
 * Turn a field the profile does not use into a section of the visitor's own.
 * Without room for one more section nothing changes.
 */
export function fieldToSection(project, key, title) {
    const text = fieldValue(project, key);
    if (!text.trim() || project.sections.length >= LIMITS.sections) return project;
    return addSection(setField(project, key, ''), { title, text });
}

export function changeTarget(project, patch) {
    const target = { ...project.target, ...patch };
    if (!MODE_BY_KEY[target.mode]) throw new Error(`Unknown mode: ${target.mode}`);
    if (target.family && !FAMILY_BY_KEY[target.family] && target.family !== 'other') target.family = '';
    return { ...project, target };
}

/** Choose the AI tool by name. What follows from it is set, and taken back with it. */
export function changeTool(project, product) {
    const before = productOf(project.target);
    const target = { ...project.target, product };
    const now = productOf(target);
    if (now === before) return { ...project, target };
    if (now?.mode) target.mode = now.mode;
    else if (before?.mode) target.mode = modeFor(PROFILE_BY_KEY[project.profile], { ...target, mode: 'chat' });
    return { ...project, target: { ...target, family: '', model: '' } };
}

/** Add names to the list of variables, as far as there is room. */
export function declareVariables(project, names) {
    const added = names.slice(0, Math.max(0, LIMITS.variables - project.variables.length))
        .map((name) => ({ name, meaning: '', example: '', value: '', required: true }));
    return added.length ? { ...project, variables: [...project.variables, ...added] } : project;
}

export function addSection(project, { title = '', text = '' } = {}) {
    if (project.sections.length >= LIMITS.sections) return project;
    return { ...project, sections: [...project.sections, { id: newId(), title, text }] };
}

export const removeAt = (list, index) => list.filter((_, position) => position !== index);

export const replaceAt = (list, index, patch) => list.map((entry, position) => (
    position === index ? { ...entry, ...patch } : entry
));

const sectionKey = (section) => `section:${section.id}`;

/** All section keys in the order of the prompt: the visitor's order first, new ones where they belong. */
export function sectionOrder(project) {
    // Examples come before the description of the result, own sections before it as well.
    const at = SECTION_KEYS.indexOf('sources');
    const natural = [
        ...SECTION_KEYS.slice(0, at), EXAMPLES_KEY, ...project.sections.map(sectionKey), ...SECTION_KEYS.slice(at),
    ];
    if (!project.order.length) return natural;
    const known = new Set(natural);
    const chosen = project.order.filter((key) => known.has(key));
    const result = [...chosen];
    const placed = new Set(chosen);
    natural.forEach((key, index) => {
        if (placed.has(key)) return;
        // Behind the nearest predecessor that is already placed.
        let position = 0;
        for (let before = index - 1; before >= 0; before -= 1) {
            const found = result.indexOf(natural[before]);
            if (found !== -1) {
                position = found + 1;
                break;
            }
        }
        result.splice(position, 0, key);
        placed.add(key);
    });
    return result;
}

/** Move a section before or behind its visible neighbour. */
export function moveSection(project, key, direction, visible) {
    const from = visible.indexOf(key);
    const neighbour = visible[from + direction];
    if (from === -1 || neighbour === undefined) return project;
    const order = sectionOrder(project).filter((entry) => entry !== key);
    order.splice(order.indexOf(neighbour) + (direction > 0 ? 1 : 0), 0, key);
    return { ...project, order };
}

export function moveToFront(project, key) {
    return { ...project, order: [key, ...sectionOrder(project).filter((entry) => entry !== key)] };
}

export function toggleSection(project, key) {
    const off = project.off.includes(key) ? project.off.filter((entry) => entry !== key) : [...project.off, key];
    return { ...project, off };
}

/**
 * Start improving an existing prompt. `text` stays untouched in `original`; its
 * placeholders become variables, so that there is an input for each at once.
 */
export function startImproving(project, text) {
    const { undeclared } = inspectVariables(project.variables, [text]);
    return declareVariables(setField({ ...project, mode: 'improve', original: text }, 'base', text), undeclared);
}
