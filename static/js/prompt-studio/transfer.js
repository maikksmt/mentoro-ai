// Project files: export and import.
//
// The format is described by docs/prompt-project.schema.json. A file comes from
// anywhere, so nothing in it is trusted: `readProject` builds a new project from
// the known properties, checks type and size of each, and ignores the rest.

import { compose } from './compose.js';
import { EXAMPLES_KEY, FIELD_BY_KEY } from './fields.js';
import { createProject, LIMITS, newId, oneLine, PROMPT_LANGUAGES } from './model.js';
import { PROFILE_BY_KEY } from './profiles.js';
import { ENVIRONMENT_BY_KEY, FAMILY_BY_KEY, joinAgent, MODE_BY_KEY, OTHER } from './targets.js';
import { isValidName } from './variables.js';
import { RATING_VALUES, RATINGS } from './versions.js';

export const FORMAT = 'mentoroai-prompt-project';
export const VERSION = 1;
/** Longest list of keys. */
const LISTED = 200;

/** `code`: too-large · not-json · other-format · newer-version · invalid. `path`: where. */
export class ImportError extends Error {
    constructor(code, path = '') {
        super(path ? `${code}: ${path}` : code);
        this.code = code;
        this.path = path;
    }
}

const invalid = (path) => { throw new ImportError('invalid', path); };

const isObject = (value) => typeof value === 'object' && value !== null && !Array.isArray(value);

function object(value, path) {
    if (value === undefined) return {};
    return isObject(value) ? value : invalid(path);
}

function text(value, path, limit = LIMITS.file) {
    if (value === undefined) return '';
    if (typeof value !== 'string' || value.length > limit) invalid(path);
    return value.replace(/\r\n?/g, '\n');
}

const line = (value, path) => text(value, path, LIMITS.line).replace(/\n/g, ' ');

function list(value, path, limit, read) {
    if (value === undefined) return [];
    if (!Array.isArray(value) || value.length > limit) invalid(path);
    return value.map((entry, index) => read(entry, `${path}[${index}]`));
}

function choice(value, path, allowed, fallback) {
    if (value === undefined) return fallback;
    return allowed.includes(value) ? value : invalid(path);
}

function timestamp(value, path) {
    const raw = text(value, path, 40);
    return raw === '' || !Number.isNaN(Date.parse(raw)) ? raw : invalid(path);
}

/** A key from our own lists. Unknown ones come from other releases and are dropped, not refused. */
const known = (value, path, table, fallback = '') => {
    const key = text(value, path, LIMITS.line);
    return Object.hasOwn(table, key) ? key : fallback;
};

function readTarget(value, path) {
    const raw = object(value, path);
    return joinAgent({
        mode: known(raw.mode, `${path}.mode`, MODE_BY_KEY, 'chat'),
        product: line(raw.product, `${path}.product`),
        family: known(raw.family, `${path}.family`, { ...FAMILY_BY_KEY, [OTHER]: true }),
        model: line(raw.model, `${path}.model`),
        environment: known(raw.environment, `${path}.environment`, { ...ENVIRONMENT_BY_KEY, [OTHER]: true }),
        environmentName: line(raw.environmentName, `${path}.environmentName`),
    });
}

function readFields(value, path) {
    const raw = object(value, path);
    return Object.fromEntries(Object.keys(FIELD_BY_KEY)
        .filter((key) => Object.hasOwn(raw, key))
        .map((key) => [key, text(raw[key], `${path}.${key}`)])
        .map(([key, content]) => [key, FIELD_BY_KEY[key].kind === 'line' ? oneLine(content) : content])
        .filter(([, content]) => content !== ''));
}

function readVariable(value, path) {
    const raw = isObject(value) ? value : invalid(path);
    const name = line(raw.name, `${path}.name`);
    if (!isValidName(name)) invalid(`${path}.name`);
    if (raw.required !== undefined && typeof raw.required !== 'boolean') invalid(`${path}.required`);
    return {
        name,
        meaning: text(raw.meaning, `${path}.meaning`),
        example: text(raw.example, `${path}.example`),
        value: text(raw.value, `${path}.value`),
        required: raw.required ?? true,
    };
}

/** Everything that belongs to a version as well as to the project itself. */
function readState(raw, path) {
    const at = (name) => (path ? `${path}.${name}` : name);
    // Ids are given anew; references in `order` and `off` follow them.
    const renamed = new Map();
    const sections = list(raw.sections, at('sections'), LIMITS.sections, (value, where) => {
        const section = isObject(value) ? value : invalid(where);
        const id = newId();
        renamed.set(`section:${line(section.id, `${where}.id`)}`, `section:${id}`);
        return { id, title: line(section.title, `${where}.title`), text: text(section.text, `${where}.text`) };
    });
    const keys = (name) => [...new Set(list(raw[name], at(name), LISTED, line)
        .map((key) => renamed.get(key) || key)
        .filter((key) => Object.hasOwn(FIELD_BY_KEY, key) || key === EXAMPLES_KEY || [...renamed.values()].includes(key)))];
    return {
        mode: choice(raw.mode, at('mode'), ['create', 'improve'], 'create'),
        level: choice(raw.level, at('level'), ['basic', 'advanced'], 'basic'),
        profile: known(raw.profile, at('profile'), PROFILE_BY_KEY, 'general'),
        target: readTarget(raw.target, at('target')),
        promptLanguage: choice(raw.promptLanguage, at('promptLanguage'), PROMPT_LANGUAGES, 'en'),
        style: choice(raw.style, at('style'), ['structured', 'compact'], 'structured'),
        output: choice(raw.output, at('output'), ['markdown', 'plain'], 'markdown'),
        fields: readFields(raw.fields, at('fields')),
        examples: list(raw.examples, at('examples'), LIMITS.examples, (value, where) => {
            const example = isObject(value) ? value : invalid(where);
            return { input: text(example.input, `${where}.input`), output: text(example.output, `${where}.output`) };
        }),
        sections,
        order: keys('order'),
        off: keys('off'),
        variables: list(raw.variables, at('variables'), LIMITS.variables, readVariable),
        original: text(raw.original, at('original')),
        free: raw.free === null || raw.free === undefined ? null : text(raw.free, at('free')),
    };
}

function readTest(value, path) {
    const raw = isObject(value) ? value : invalid(path);
    const ratings = object(raw.ratings, `${path}.ratings`);
    return {
        id: newId(),
        system: line(raw.system, `${path}.system`),
        date: timestamp(raw.date, `${path}.date`),
        response: text(raw.response, `${path}.response`),
        note: text(raw.note, `${path}.note`),
        ratings: Object.fromEntries(RATINGS.filter((key) => Object.hasOwn(ratings, key))
            .map((key) => [key, choice(ratings[key], `${path}.ratings.${key}`, RATING_VALUES, '')])),
    };
}

function readVersion(value, path) {
    const raw = isObject(value) ? value : invalid(path);
    const state = readState(object(raw.state, `${path}.state`), `${path}.state`);
    return {
        id: newId(),
        name: line(raw.name, `${path}.name`),
        note: text(raw.note, `${path}.note`),
        created: timestamp(raw.created, `${path}.created`),
        state,
        // Derived, so it cannot say anything else than the state does.
        text: compose(createProject(state)).text,
        tests: list(raw.tests, `${path}.tests`, LIMITS.tests, readTest),
    };
}

/** Build a clean project from untrusted data, or throw an `ImportError`. */
export function readProject(raw) {
    if (!isObject(raw)) invalid('project');
    return createProject({
        name: line(raw.name, 'name'),
        ...readState(raw, ''),
        dismissed: list(raw.dismissed, 'dismissed', LISTED, line),
        versions: list(raw.versions, 'versions', LIMITS.versions, readVersion),
    });
}

/** Keys of sections that are gone, and hints hidden long ago, only take up room. */
function tidy(state) {
    const existing = new Set([...Object.keys(FIELD_BY_KEY), EXAMPLES_KEY, ...state.sections.map(({ id }) => `section:${id}`)]);
    return { ...state, order: state.order.filter((key) => existing.has(key)), off: state.off.filter((key) => existing.has(key)) };
}

/** What goes into a file or into storage. */
export function toFile(project) {
    const { id: _id, ...data } = project;
    return {
        format: FORMAT, version: VERSION, project: {
            ...tidy(data),
            dismissed: data.dismissed.slice(-LISTED),
            // The text of a version follows from its state.
            versions: data.versions.map(({ text: _text, state, ...version }) => ({ ...version, state: tidy(state) })),
        },
    };
}

/** The content of a project file. Throws an `ImportError` rather than write one that cannot be opened again. */
export function exportProject(project) {
    const content = `${JSON.stringify(toFile(project), null, 1)}\n`;
    importProject(content);
    return content;
}

export function fromFile(data) {
    if (!isObject(data) || data.format !== FORMAT) throw new ImportError('other-format');
    if (!Number.isInteger(data.version) || data.version < 1) throw new ImportError('invalid', 'version');
    if (data.version > VERSION) throw new ImportError('newer-version');
    return readProject(data.project);
}

export function importProject(content) {
    if (new TextEncoder().encode(content).length > LIMITS.file) throw new ImportError('too-large');
    let data;
    try {
        data = JSON.parse(content);
    } catch {
        throw new ImportError('not-json');
    }
    return fromFile(data);
}

/** A file name every system accepts. */
export function fileName(project, extension) {
    const name = project.name.normalize('NFKD').replace(/ß/g, 'ss').replace(/\p{M}/gu, '')
        .replace(/[^A-Za-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60).toLowerCase();
    return `${name || 'prompt'}.${extension}`;
}
