// Saved versions of a project and the visitor's notes about trying them out.
//
// A version holds the complete state without the list of versions, so opening
// one brings everything back: fields, variables, target, order.

import { compose } from './compose.js';
import { LIMITS, newId } from './model.js';

export const RATINGS = ['task', 'facts', 'relevance', 'format'];
export const RATING_VALUES = ['', 'yes', 'partly', 'no'];

const STATE_KEYS = ['level', 'profile', 'target', 'promptLanguage', 'style', 'output', 'fields', 'examples', 'sections', 'order',
    'off', 'variables', 'original', 'free', 'mode'];

export const stateOf = (project) => Object.fromEntries(STATE_KEYS.map((key) => [key, project[key]]));

const sameState = (one, other) => JSON.stringify(stateOf(one)) === JSON.stringify(stateOf(other));

export const isSaved = (project) => project.versions.some((version) => sameState(version.state, project));

export const isFull = (project) => project.versions.length >= LIMITS.versions;

export function addVersion(project, { name = '', note = '', created = new Date().toISOString() } = {}) {
    if (isFull(project)) return project;
    const version = { id: newId(), name, note, created, state: stateOf(project), text: compose(project).text, tests: [] };
    return { ...project, versions: [...project.versions, version] };
}

/** Whether the current state survives being replaced: `keepCurrent` has room, or need not act. */
export const canKeep = (project) => !isFull(project) || isSaved(project);

/** Keep the current state unless a version already holds it. Ask `canKeep` first. */
export function keepCurrent(project, name) {
    return isSaved(project) ? project : addVersion(project, { name });
}

/** Work on with an earlier version. The state left behind becomes a version, too. */
export function openVersion(project, id, keptName) {
    const version = project.versions.find((entry) => entry.id === id);
    if (!version) return project;
    // Without room for the current state, opening would lose it.
    if (!canKeep(project)) return project;
    return { ...keepCurrent(project, keptName), ...version.state };
}

export const removeVersion = (project, id) => ({ ...project, versions: project.versions.filter((version) => version.id !== id) });

function changeVersion(project, id, change) {
    return { ...project, versions: project.versions.map((version) => (version.id === id ? { ...version, ...change(version) } : version)) };
}

export const renameVersion = (project, id, name) => changeVersion(project, id, () => ({ name }));

export const emptyTest = (date) => ({ system: '', date, response: '', note: '', ratings: {} });

const isDate = (value) => /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value));

/** Without room for one more note nothing changes. */
export function addTest(project, id, test) {
    return changeVersion(project, id, ({ tests }) => (
        tests.length >= LIMITS.tests ? {} : {
            tests: [...tests, {
                ...test, id: newId(), system: test.system.slice(0, LIMITS.line), date: isDate(test.date) ? test.date : '',
            }],
        }
    ));
}

export const removeTest = (project, id, testId) => changeVersion(
    project, id, ({ tests }) => ({ tests: tests.filter((test) => test.id !== testId) }),
);
