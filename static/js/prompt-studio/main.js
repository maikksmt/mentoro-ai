// Starts the editor and connects its parts.

import { compose } from './compose.js';
import { fill, gettext, ngettext } from './i18n.js';
import { createHistory } from './history.js';
import { createProject, isEmpty, setField, startImproving } from './model.js';
import { check } from './rules.js';
import { createStorage, STORAGE_KEY } from './storage.js';
import { addVersion, canKeep, isFull, isSaved, keepCurrent } from './versions.js';
import { byId } from './ui/dom.js';
import { createCheck } from './ui/check.js';
import { createEditor } from './ui/editor.js';
import { createFilesPanel, STORAGE_PROBLEMS } from './ui/files-panel.js';
import { createImprovePanel } from './ui/improve-panel.js';
import { ask, askPassword, copy, say } from './ui/messages.js';
import { createPreview } from './ui/preview.js';
import { createVersionsPanel, isStarted } from './ui/versions-panel.js';

const AREAS = ['create', 'improve'];
const TYPING_PAUSE = 120;
const STORING_PAUSE = 600;

const data = JSON.parse(byId('prompt-studio-data').textContent);
const root = byId('prompt-studio');

const fresh = (mode) => createProject({ mode, promptLanguage: data.language });

/**
 * What lies open in an area. `safe` is the state that exists elsewhere, too:
 * in the storage, in a file, or because nothing was written yet. `drafts` are
 * texts that wait next to the project until the visitor adds them.
 */
const newSlot = (project, { stored = false } = {}) => ({
    history: createHistory(project), safe: project, stored,
    drafts: { paste: '', feedback: '', answer: '', tests: new Map() },
});

// One project per area. Both stay in memory while the visitor switches.
const slots = Object.fromEntries(AREAS.map((mode) => [mode, newSlot(fresh(mode))]));
let area = 'create';
let leaving = false;
let typing;
let storing;
const storage = createStorage();

const slot = () => slots[area];
const isChanged = ({ history, safe, stored }) => history.current !== safe && (stored || !isEmpty(history.current));
const hasDrafts = ({ drafts }) => [drafts.paste, drafts.feedback, drafts.answer].some((text) => text.trim())
    || [...drafts.tests.values()].some(isStarted);
const isUnsaved = (entry) => isChanged(entry) || hasDrafts(entry);

const app = {
    storage,
    say,
    copy,
    ask,

    get project() { return slot().history.current; },
    get drafts() { return slot().drafts; },

    /** Every change goes through here. `tag` joins quick changes to one undo step. */
    update(change, tag = null) {
        const before = app.project;
        const next = change(before);
        if (next === before) return;
        slot().history.push(next, tag);
        if (slot().stored) {
            clearTimeout(storing);
            storing = setTimeout(storeAll, STORING_PAUSE);
        }
        editor.render();
        clearTimeout(typing);
        if (tag) typing = setTimeout(renderResults, TYPING_PAUSE);
        else renderResults();
    },

    sayRemoved: () => say(gettext('Removed. "Undo" brings it back.')),
    redraw: () => renderAll(),
    reveal(key) {
        showView('edit');
        editor.reveal(key);
    },

    // -- improving ------------------------------------------------------

    startImproving(text) {
        app.drafts.paste = '';
        app.update((project) => startImproving(project, text));
        byId('ps-field-base').focus();
    },

    /** Whether the state can be left behind as a version. If not, say why nothing happens. */
    mayLeaveState() {
        if (canKeep(app.project)) return true;
        say(gettext('The list of versions is full. Delete one first, so that nothing is lost.'), { problem: true });
        return false;
    },

    backToOriginal() {
        if (!app.mayLeaveState()) return;
        app.update((project) => ({
            ...startImproving({ ...keepCurrent(project, gettext('Before returning to the original')), fields: {}, examples: [], sections: [], free: null, off: [], order: [] },
                project.original),
        }));
        say(gettext('The original is the working version again. The previous state is kept as a version.'));
    },

    leaveFreeText() {
        if (!app.mayLeaveState()) return;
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
        if (!app.mayLeaveState()) return false;
        const project = keepCurrent(app.project, gettext('Before the revision'));
        const next = setField({
            ...project, mode: 'improve', original: project.original || compose(app.project).text, fields: {}, examples: [], sections: [],
            free: null, off: [], order: [],
        }, 'base', text);
        if (area === 'create') {
            if (!await mayReplace('improve')) return false;
            slots.improve = slots.create;
            slots.create = newSlot(fresh('create'));
            slots.improve.history.push(next);
            location.hash = 'improve';
            show('improve');
        } else app.update(() => next);
        storeAll();
        say(gettext('The revised prompt is the working version. The previous state is kept as a version.'));
        renderAll();
        byId('ps-field-base').focus();
        return true;
    },

    // -- projects -------------------------------------------------------

    isStored: () => slot().stored,
    isOpen: (id) => AREAS.some((mode) => slots[mode].history.current.id === id),
    markSafe() { slot().safe = app.project; },

    /** Ask for the password if the storage is not open yet. */
    async unlock() {
        const { state } = await storage.refresh();
        if (state === 'damaged' || state === 'unavailable') say(STORAGE_PROBLEMS[state](), { problem: true });
        const open = state === 'open' || ((state === 'empty' || state === 'locked') && await askPassword(state === 'empty', async (password) => {
            const result = await storage.unlock(password);
            return result.ok ? null : STORAGE_PROBLEMS[result.reason]();
        }));
        renderResults();
        return open;
    },

    async setStored(on) {
        const entry = slot();
        if (on) {
            // Storing again after a deletion is a decision, not a late save.
            if (await app.unlock() && await store(entry, { again: true })) {
                say(gettext('Stored on this device, encrypted. Changes are stored as well.'));
            }
        } else if (await erase(entry.history.current.id)) say(gettext('Removed from this device. The project stays open here.'));
        renderResults();
    },

    async forgetStored(id) {
        const done = await erase(id);
        if (!storage.view.count) byId('ps-resume').hidden = true;
        if (done) say(gettext('Deleted from this device.'));
        renderResults();
    },

    /** Open a project in the area it belongs to. Resolves with false if the visitor keeps the current one. */
    async openProject(project, { stored = false } = {}) {
        if (!await mayReplace(project.mode)) return false;
        slots[project.mode] = newSlot(project, { stored });
        location.hash = project.mode === 'improve' ? 'improve' : 'create';
        show(project.mode);
        return true;
    },

    async openStored(id) {
        const { ok, project, reason } = await storage.load(id);
        if (!ok) {
            say(reason === 'damaged' ? gettext('The stored project is damaged and cannot be opened.') : STORAGE_PROBLEMS[reason](), { problem: true });
            await storage.refresh();
            renderResults();
        } else if (await app.openProject(project, { stored: true })) {
            byId('ps-resume').hidden = true;
            say(gettext('Project opened.'));
        }
    },
};

/** What a question about losing work has to name. */
const lossOf = (entries, text) => [
    entries.some(isChanged) ? text : '',
    entries.some(hasDrafts) ? gettext('Texts you have not added yet are not part of the project: a pasted prompt, feedback, the answer of an AI or a test note. They are lost.') : '',
].filter(Boolean).join(' ');

/** Ask before the project in an area is replaced. */
async function mayReplace(mode) {
    const entry = slots[mode];
    // What was typed a moment ago is not in the storage yet.
    if (entry.stored) await store(entry);
    if (!isUnsaved(entry)) return true;
    return Boolean(await ask(gettext('Replace the current prompt?'),
        lossOf([entry], mode === 'improve' ? gettext('The prompt in "Improve" is not stored and would be lost.')
            : gettext('The prompt in "Create" is not stored and would be lost.')),
        [{ key: 'replace', label: gettext('Replace'), style: 'btn-error' }]));
}

/** Store the current state of an area. Says what went wrong; the interface then shows it as not stored. */
async function store(entry, { again = false } = {}) {
    const { current } = entry.history;
    if (!again && (!entry.stored || current === entry.safe)) return entry.stored;
    const { ok, reason } = await storage.save(current, { again });
    if (ok) {
        entry.safe = current;
        entry.stored = true;
        return true;
    }
    // Deleted on purpose while this was on its way: nothing to report.
    if (!again && !entry.stored) return false;
    entry.stored = false;
    entry.safe = null;
    say(STORAGE_PROBLEMS[reason](), { problem: true });
    // The same work under a new id can be stored beside the other state.
    if (reason === 'conflict') {
        const id = crypto.randomUUID();
        entry.history.rewrite((project) => ({ ...project, id }));
    }
    renderResults();
    return false;
}

function storeAll() {
    clearTimeout(storing);
    return Promise.all(AREAS.map((mode) => store(slots[mode])));
}

/** Delete one stored project, or all. An open one is only "not stored" once it is really gone. */
async function erase(id) {
    const affected = AREAS.map((mode) => slots[mode]).filter((entry) => entry.stored && (!id || entry.history.current.id === id));
    // First, so that no save that is still waiting brings it back.
    affected.forEach((entry) => { entry.stored = false; });
    const { ok, reason } = id ? await storage.remove(id) : await storage.clear();
    affected.forEach((entry) => {
        entry.stored = !ok;
        // From now on only this page has it, so leaving asks again.
        if (ok) entry.safe = null;
    });
    if (!ok) {
        say(reason === 'damaged' ? STORAGE_PROBLEMS.damaged()
            : gettext('It could not be deleted and is still on this device. Try again, or delete the website data in the settings of your browser.'), { problem: true });
    }
    return ok;
}

/** Another tab changed the storage. */
async function followStorage() {
    await storage.refresh();
    const gone = AREAS.map((mode) => slots[mode]).filter((entry) => entry.stored && !storage.has(entry.history.current.id));
    gone.forEach((entry) => {
        entry.stored = false;
        entry.safe = null;
    });
    if (gone.length) say(STORAGE_PROBLEMS.deleted(), { problem: true });
    renderResults();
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
    storeAll();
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
    const entry = slot();
    if (entry.stored) await store(entry);
    const answer = isUnsaved(entry) ? await ask(gettext('Start again?'),
        lossOf([entry], gettext('This project with all its versions and notes is not stored and would be lost.')),
        [{ key: 'new', label: gettext('Start again'), style: 'btn-error' }]) : 'new';
    if (!answer) return;
    slots[area] = newSlot(fresh(area));
    renderAll();
});
window.addEventListener('hashchange', () => {
    if (areaFromHash() !== area) show(areaFromHash());
});

function step(direction) {
    const before = app.project;
    slot().history[direction]();
    // Back at the empty input, the pasted prompt is there to be changed.
    if (before.original && !app.project.original && !app.drafts.paste) app.drafts.paste = before.original;
    storeAll();
    renderAll();
    const element = byId(`ps-${direction}`);
    if (element.disabled) byId(direction === 'undo' ? 'ps-redo' : 'ps-undo').focus();
}

// -- leaving the page ---------------------------------------------------

const unsaved = () => AREAS.map((mode) => slots[mode]).filter(isUnsaved);

/** Offer to keep the work before a link or the language menu leaves the page. */
async function mayLeave() {
    await storeAll();
    const entries = unsaved();
    if (!entries.length) return true;
    const changed = entries.filter(isChanged);
    const answer = await ask(gettext('Leave the Prompt Studio?'), lossOf(entries, gettext('Your work is not stored and is lost when you leave this page.')), [
        ...(changed.length && storage.available() ? [{ key: 'store', label: gettext('Store on this device and leave'), style: 'btn-primary' }] : []),
        { key: 'leave', label: gettext('Leave without storing') },
    ], gettext('Stay here'));
    if (answer === 'store') {
        if (!await app.unlock()) return false;
        const results = await Promise.all(changed.map((entry) => store(entry, { again: true })));
        renderResults();
        return results.every(Boolean);
    }
    return answer === 'leave';
}

document.addEventListener('click', async (event) => {
    const link = event.target.closest?.('a[href]');
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (link.target === '_blank' || link.hasAttribute('download') || link.getAttribute('href').startsWith('#')) return;
    const url = new URL(link.href);
    if (url.pathname === location.pathname && url.origin === location.origin) return;
    if (!unsaved().length) return;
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
    if (!unsaved().length) return;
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
    if (leaving || !unsaved().length) return;
    event.preventDefault();
});
// Encrypting takes a moment, which a closing page may not have. Hiding comes first.
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') storeAll();
});
window.addEventListener('storage', (event) => {
    if (event.key === STORAGE_KEY || event.key === null) followStorage();
});

// -- start --------------------------------------------------------------

async function start() {
    let next = areaFromHash();
    if (data.template) {
        const { title, text, tool } = data.template;
        const project = startImproving({ ...fresh('improve'), name: title }, text);
        slots.improve = newSlot(tool ? { ...project, target: { ...project.target, product: tool } } : project);
        next = 'improve';
    } else if (data.tool) {
        AREAS.forEach((mode) => {
            const project = fresh(mode);
            slots[mode] = newSlot({ ...project, target: { ...project.target, product: data.tool } });
        });
    }
    if (data.template || data.tool || data.templateMissing || data.toolMissing) {
        // Back to the plain address: reloading or switching the language must
        // not fetch the template again over the visitor's own text.
        history.replaceState(null, '', location.pathname + (next === 'improve' ? '#improve' : location.hash));
        languageMenu?.querySelectorAll('option').forEach((option) => { option.dataset.next = option.dataset.next.split('?')[0]; });
    }
    const { count } = await storage.refresh();
    byId('ps-loading').remove();
    root.hidden = false;
    showView('edit');
    show(next);

    if (data.templateMissing) say(gettext('This template is not available. You can start with an empty prompt.'), { problem: true });
    else if (data.toolMissing) say(gettext('This tool is not in the catalogue. The prompt stays independent of a tool.'), { problem: true });
    else if (data.template) say(fill(gettext('Copy of "{title}". The published template stays unchanged.'), { title: data.template.title }));

    if (count) {
        byId('ps-resume-text').textContent = fill(ngettext('{count} project is stored on this device.', '{count} projects are stored on this device.', count), { count });
        byId('ps-resume').hidden = false;
        byId('ps-resume-open').addEventListener('click', async () => {
            if (!await app.unlock()) return;
            byId('ps-files').open = true;
            byId('ps-files').scrollIntoView();
            byId('ps-files').querySelector('summary').focus();
        });
    }
}

start();
