// Starts the editor and connects its parts.

import { compose } from './compose.js';
import { fill, gettext, ngettext } from './i18n.js';
import { createHistory } from './history.js';
import { createProject, isEmpty, setField, startImproving } from './model.js';
import { check } from './rules.js';
import { createStorage } from './storage.js';
import { addVersion, isFull, isSaved, keepCurrent } from './versions.js';
import { ImportError } from './transfer.js';
import { byId } from './ui/dom.js';
import { createCheck } from './ui/check.js';
import { createEditor } from './ui/editor.js';
import { createFilesPanel, STORAGE_PROBLEMS } from './ui/files-panel.js';
import { createImprovePanel } from './ui/improve-panel.js';
import { ask, copy, say } from './ui/messages.js';
import { createPreview } from './ui/preview.js';
import { createVersionsPanel } from './ui/versions-panel.js';

const AREAS = ['create', 'improve'];
const TYPING_PAUSE = 120;
const STORING_PAUSE = 600;

const data = JSON.parse(byId('prompt-studio-data').textContent);
const root = byId('prompt-studio');

const fresh = (mode) => createProject({ mode, promptLanguage: data.language });

// One project per area. Both stay in memory while the visitor switches.
const slots = Object.fromEntries(AREAS.map((mode) => {
    const project = fresh(mode);
    return [mode, { history: createHistory(project), safe: project, stored: false }];
}));
let area = 'create';
let leaving = false;
let typing;
let storing;

const slot = () => slots[area];
const isUnsaved = ({ history, safe, stored }) => !stored && history.current !== safe && !isEmpty(history.current);

const app = {
    storage: createStorage(),
    drafts: { paste: '' },
    say,
    copy,
    ask,

    get project() { return slot().history.current; },

    /** Every change goes through here. `tag` joins quick changes to one undo step. */
    update(change, tag = null) {
        const before = app.project;
        const next = change(before);
        if (next === before) return;
        slot().history.push(next, tag);
        if (slot().stored) {
            clearTimeout(storing);
            storing = setTimeout(store, STORING_PAUSE);
        }
        editor.render();
        clearTimeout(typing);
        if (tag) typing = setTimeout(renderResults, TYPING_PAUSE);
        else renderResults();
    },

    redraw: () => renderAll(),
    reveal(key) {
        showView('edit');
        editor.reveal(key);
    },

    // -- improving ------------------------------------------------------

    startImproving(text) {
        app.update((project) => startImproving(project, text));
        app.drafts.paste = '';
        byId('ps-field-base').focus();
    },

    backToOriginal() {
        app.update((project) => ({
            ...startImproving({ ...keepCurrent(project, gettext('Before returning to the original')), fields: {}, examples: [], sections: [], free: null, off: [], order: [] },
                project.original),
        }));
        say(gettext('The original is the working version again. The previous state is kept as a version.'));
    },

    leaveFreeText() {
        app.update((project) => ({ ...keepCurrent(project, gettext('Freely edited text')), free: null }));
        say(gettext('Back to the form. The freely edited text is kept as a version.'));
    },

    saveVersion() {
        if (isSaved(app.project)) {
            say(gettext('This state is already saved as a version.'));
            return;
        }
        if (isFull(app.project)) {
            say(gettext('The list of versions is full. Delete one to save another.'), { problem: true });
            return;
        }
        app.update((project) => addVersion(project));
        say(slot().stored ? gettext('Version saved.')
            : gettext('Version saved in this project. It is lost with the page unless you store or download the project.'));
    },

    useFeedback(version, test, ratings) {
        byId('ps-meta').open = true;
        improvePanel.useFeedback([ratings.join('\n'), test.note].filter(Boolean).join('\n'));
    },

    /** A revised prompt from elsewhere continues in "Improve", with all versions. */
    async useRevision(text) {
        const project = keepCurrent(app.project, gettext('Before the revision'));
        const next = setField({
            ...project, mode: 'improve', original: project.original || compose(app.project).text, fields: {}, examples: [], sections: [],
            free: null, off: [], order: [],
        }, 'base', text);
        if (area === 'create') {
            if (!await mayReplace('improve')) return false;
            slots.improve = slots.create;
            open('create', fresh('create'));
            slots.improve.history.push(next);
            location.hash = 'improve';
            show('improve');
        } else app.update(() => next);
        if (slot().stored) store();
        say(gettext('The revised prompt is the working version. The previous state is kept as a version.'));
        renderAll();
        byId('ps-field-base').focus();
        return true;
    },

    // -- projects -------------------------------------------------------

    isStored: () => slot().stored,
    isOpen: (id) => AREAS.some((mode) => slots[mode].history.current.id === id),
    markSafe() { slot().safe = app.project; },

    setStored(on) {
        if (on) {
            slot().stored = true;
            if (store()) say(gettext('Stored on this device. Changes are stored as well.'));
        } else {
            slot().stored = false;
            // From now on only this page has it, so leaving asks again.
            slot().safe = null;
            app.storage.remove(app.project.id);
            say(gettext('Removed from this device. The project stays open here.'));
        }
        renderResults();
    },

    forgetStored(id) {
        const done = id ? app.storage.remove(id) : app.storage.clear();
        AREAS.map((mode) => slots[mode]).filter(({ history }) => !id || history.current.id === id).forEach((entry) => { entry.stored = false; });
        byId('ps-resume').hidden = true;
        say(done ? gettext('Deleted from this device.') : STORAGE_PROBLEMS.unavailable(), { problem: !done });
        renderResults();
    },

    /** Open a project in the area it belongs to. Resolves with false if the visitor keeps the current one. */
    async openProject(project, { stored = false } = {}) {
        // What was typed a moment ago is not in the storage yet.
        if (slot().stored) store();
        if (!await mayReplace(project.mode)) return false;
        open(project.mode, project, { stored });
        location.hash = project.mode === 'improve' ? 'improve' : 'create';
        show(project.mode);
        return true;
    },

    async openStored(id) {
        try {
            const project = app.storage.load(id);
            if (project && await app.openProject(project, { stored: true })) {
                byId('ps-resume').hidden = true;
                say(gettext('Project opened.'));
            }
        } catch (error) {
            if (!(error instanceof ImportError)) throw error;
            say(gettext('The stored project is damaged and cannot be opened.'), { problem: true });
        }
    },
};

function open(mode, project, { stored = false, history = createHistory(project) } = {}) {
    slots[mode] = { history, safe: project, stored };
}

/** Ask before the project in an area is replaced. */
async function mayReplace(mode) {
    if (!isUnsaved(slots[mode])) return true;
    return Boolean(await ask(gettext('Replace the current prompt?'),
        mode === 'improve' ? gettext('The prompt in "Improve" is not stored and would be lost.')
            : gettext('The prompt in "Create" is not stored and would be lost.'),
        [{ key: 'replace', label: gettext('Replace'), style: 'btn-error' }]));
}

function store() {
    clearTimeout(storing);
    const entry = slot();
    if (!entry.stored) return false;
    const result = app.storage.save(entry.history.current);
    if (result.ok) {
        entry.safe = entry.history.current;
        return true;
    }
    entry.stored = false;
    say(STORAGE_PROBLEMS[result.reason](), { problem: true });
    if (result.reason === 'conflict') {
        // The same work under a new id can be stored beside the other state.
        entry.history.push({ ...entry.history.current, id: crypto.randomUUID() });
    }
    renderResults();
    return false;
}

const editor = createEditor(app, byId('ps-editor-body'));
const preview = createPreview(app, byId('ps-preview-body'));
const checkPanel = createCheck(app, byId('ps-check-body'));
const versionsPanel = createVersionsPanel(app, byId('ps-versions-body'));
const improvePanel = createImprovePanel(app, byId('ps-meta-body'));
const filesPanel = createFilesPanel(app, byId('ps-files-body'));

function renderResults() {
    clearTimeout(typing);
    const { project } = app;
    const { history } = slot();
    const findings = check(project);
    editor.renderLive();
    editor.mark(isEmpty(project) ? [] : findings);
    preview.render();
    checkPanel.render(findings);
    versionsPanel.render();
    improvePanel.render();
    filesPanel.render();
    byId('ps-undo').disabled = !history.canUndo;
    byId('ps-redo').disabled = !history.canRedo;
    byId('ps-new').disabled = isEmpty(project);
    document.querySelectorAll('[name="ps-level"]').forEach((input) => { input.checked = input.value === project.level; });
}

function renderAll() {
    editor.render();
    renderResults();
}

// -- areas and views ----------------------------------------------------

function show(next) {
    if (slot().stored) store();
    area = next;
    root.dataset.area = next;
    document.querySelectorAll('[data-ps-area]').forEach((link) => {
        if (link.dataset.psArea === next) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
    });
    renderAll();
}

/** On small screens one of the three parts is visible at a time. */
function showView(view) {
    root.dataset.view = view;
    document.querySelectorAll('[data-ps-view]').forEach((element) => element.setAttribute('aria-pressed', String(element.dataset.psView === view)));
}

const areaFromHash = () => (location.hash === '#improve' ? 'improve' : 'create');

document.querySelectorAll('[data-ps-view]').forEach((element) => element.addEventListener('click', () => {
    showView(element.dataset.psView);
    if (root.getBoundingClientRect().top < 0) root.scrollIntoView();
}));
document.querySelectorAll('[data-ps-copy]').forEach((element) => element.addEventListener('click', () => preview.copyPrompt()));
document.querySelectorAll('[name="ps-level"]').forEach((input) => input.addEventListener('change', () => {
    app.update((project) => ({ ...project, level: input.value }));
}));
byId('ps-undo').addEventListener('click', () => step('undo'));
byId('ps-redo').addEventListener('click', () => step('redo'));
byId('ps-new').addEventListener('click', async () => {
    const answer = isUnsaved(slot()) ? await ask(gettext('Start again?'),
        gettext('This project with all its versions and notes is not stored and would be lost.'),
        [{ key: 'new', label: gettext('Start again'), style: 'btn-error' }]) : 'new';
    if (!answer) return;
    if (slot().stored) store();
    open(area, fresh(area));
    app.drafts.paste = '';
    renderAll();
});
window.addEventListener('hashchange', () => {
    if (areaFromHash() !== area) show(areaFromHash());
});

function step(direction) {
    slot().history[direction]();
    if (slot().stored) store();
    renderAll();
    const element = byId(`ps-${direction}`);
    if (element.disabled) byId(direction === 'undo' ? 'ps-redo' : 'ps-undo').focus();
}

// -- leaving the page ---------------------------------------------------

const unsaved = () => AREAS.map((mode) => slots[mode]).filter(isUnsaved);
const hasDrafts = () => Boolean(app.drafts.paste.trim()) || improvePanel.hasDraft();

/** Offer to keep the work before a link or the language menu leaves the page. */
async function mayLeave() {
    const entries = unsaved();
    if (!entries.length && !hasDrafts()) return true;
    const answer = await ask(gettext('Leave the Prompt Studio?'), gettext('Your work is not stored and is lost when you leave this page.'), [
        ...(entries.length && app.storage.available() ? [{ key: 'store', label: gettext('Store on this device and leave'), style: 'btn-primary' }] : []),
        { key: 'leave', label: gettext('Leave without storing') },
    ], gettext('Stay here'));
    if (answer === 'store') {
        return entries.every((entry) => {
            const result = app.storage.save(entry.history.current);
            if (result.ok) entry.stored = true;
            else say(STORAGE_PROBLEMS[result.reason](), { problem: true });
            return result.ok;
        });
    }
    return answer === 'leave';
}

document.addEventListener('click', async (event) => {
    const link = event.target.closest?.('a[href]');
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (link.target === '_blank' || link.hasAttribute('download') || link.getAttribute('href').startsWith('#')) return;
    const url = new URL(link.href);
    if (url.pathname === location.pathname && url.origin === location.origin) return;
    if (!unsaved().length && !hasDrafts()) return;
    event.preventDefault();
    if (await mayLeave()) {
        leaving = true;
        location.assign(link.href);
    }
});

// The language menu submits by itself. Caught on the way down, it can wait for an answer.
const languageMenu = document.querySelector('form select[name="language"]');
document.addEventListener('change', async (event) => {
    if (event.target !== languageMenu || leaving) return;
    if (!unsaved().length && !hasDrafts()) return;
    event.stopImmediatePropagation();
    const chosen = languageMenu.value;
    languageMenu.value = data.language;
    if (await mayLeave()) {
        leaving = true;
        languageMenu.value = chosen;
        languageMenu.dispatchEvent(new Event('change', { bubbles: true }));
    }
}, true);

window.addEventListener('beforeunload', (event) => {
    if (leaving || (!unsaved().length && !hasDrafts())) return;
    event.preventDefault();
});
window.addEventListener('pagehide', () => {
    if (slot().stored) store();
});

// -- start --------------------------------------------------------------

function start() {
    let next = areaFromHash();
    if (data.template) {
        const { title, text, tool } = data.template;
        const project = startImproving({ ...fresh('improve'), name: title }, text);
        open('improve', tool ? { ...project, target: { ...project.target, product: tool } } : project);
        next = 'improve';
    } else if (data.tool) {
        AREAS.forEach((mode) => {
            const project = fresh(mode);
            open(mode, { ...project, target: { ...project.target, product: data.tool } });
        });
    }
    if (data.template || data.tool || data.templateMissing || data.toolMissing) {
        // Back to the plain address: reloading or switching the language must
        // not fetch the template again over the visitor's own text.
        history.replaceState(null, '', location.pathname + (next === 'improve' ? '#improve' : location.hash));
        languageMenu?.querySelectorAll('option').forEach((option) => { option.dataset.next = option.dataset.next.split('?')[0]; });
    }
    byId('ps-loading').remove();
    root.hidden = false;
    showView('edit');
    show(next);

    if (data.templateMissing) say(gettext('This template is not available. You can start with an empty prompt.'), { problem: true });
    else if (data.toolMissing) say(gettext('This tool is not in the catalogue. The prompt stays independent of a tool.'), { problem: true });
    else if (data.template) say(fill(gettext('Copy of "{title}". The published template stays unchanged.'), { title: data.template.title }));

    const count = app.storage.list().length;
    if (count) {
        byId('ps-resume-text').textContent = fill(ngettext('{count} project is stored on this device.', '{count} projects are stored on this device.', count), { count });
        byId('ps-resume').hidden = false;
        byId('ps-resume-open').addEventListener('click', () => {
            byId('ps-files').open = true;
            byId('ps-files').scrollIntoView();
            byId('ps-files').querySelector('summary').focus();
        });
    }
}

start();
