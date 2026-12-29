// Starts the editor and connects its parts.

import { createAccountStorage } from './account.js';
import { compose } from './compose.js';
import { fill, gettext } from './i18n.js';
import { createHistory } from './history.js';
import { changeTool, createProject, isEmpty, setField, startImproving } from './model.js';
import { check } from './rules.js';
import { createStorage, STORAGE_KEY } from './storage.js';
import { addVersion, canKeep, isFull, isSaved, keepCurrent } from './versions.js';
import { byId } from './ui/dom.js';
import { createCheck } from './ui/check.js';
import { createEditor } from './ui/editor.js';
import { createFilesPanel } from './ui/files-panel.js';
import { createImprovePanel } from './ui/improve-panel.js';
import { ask, askPassword, copy, say } from './ui/messages.js';
import { PASSWORD_TEXTS, PLACES, problemOf } from './ui/places.js';
import { createPreview } from './ui/preview.js';
import { createVersionsPanel, isStarted } from './ui/versions-panel.js';

const AREAS = ['create', 'improve'];
const TYPING_PAUSE = 120;
// Storing on the device costs nothing, storing in the account a request.
const STORING_PAUSE = { device: 600, account: 2_000 };
const RETRY_PAUSE = 15_000;

const data = JSON.parse(byId('prompt-studio-data').textContent);
const root = byId('prompt-studio');

const fresh = (mode) => createProject({ mode, promptLanguage: data.language });

/**
 * What lies open in an area. `safe` is the state that exists elsewhere, too:
 * in the storage, in a file, or because nothing was written yet. `drafts` are
 * texts that wait next to the project until the visitor adds them. `stored` is
 * the place that receives every change: false, 'device' or 'account'.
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
let retrying;
const storage = createStorage();
// The account only for users who switched it on. Everybody else has the device.
const account = data.account?.url ? createAccountStorage(data.account) : null;
const places = { device: storage, ...(account ? { account } : {}) };

const slot = () => slots[area];
const isChanged = ({ history, safe, stored }) => history.current !== safe && (stored || !isEmpty(history.current));
const hasDrafts = ({ drafts }) => [drafts.paste, drafts.feedback, drafts.answer].some((text) => text.trim())
    || [...drafts.tests.values()].some(isStarted);
const isUnsaved = (entry) => isChanged(entry) || hasDrafts(entry);

const app = {
    storage,
    account,
    accountHint: data.account,
    places,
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
            storing = setTimeout(storeAll, STORING_PAUSE[slot().stored]);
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

    storedIn: () => slot().stored,
    isOpen: (id, place) => AREAS.some((mode) => slots[mode].stored === place && slots[mode].history.current.id === id),
    markSafe() { slot().safe = app.project; },

    /** Make a place ready: ask for its password if there is one and it is not known yet. */
    async unlock(place = 'device') {
        const { state } = await places[place].refresh();
        // Nothing is on this device yet: the first project chooses the password.
        const create = state === 'empty';
        let open = state === 'open';
        if (create || state === 'locked') {
            open = await askPassword(create, PASSWORD_TEXTS[place][create ? 'create' : 'unlock'](), async (password) => {
                const result = await places[place].unlock(password);
                return result.ok ? null : problemOf(result.reason, place);
            });
        } else if (!open) say(problemOf(state, place), { problem: true });
        renderResults();
        return open;
    },

    /** Store the project in a place from now on, or nowhere (false). It leaves the place where it was. */
    async setStored(place) {
        const entry = slot();
        const before = entry.stored;
        const { id } = entry.history.current;
        if (place === before) return;
        if (!place) {
            if (await erase(id, before)) say(PLACES[before].removed());
        } else if (await app.unlock(place) && await store(entry, { again: true, place })) {
            // Storing again after a deletion is a decision, not a late save.
            const { ok: left, reason } = before ? await places[before].remove(id) : { ok: true };
            say(left ? PLACES[place].stored() : `${PLACES[place].stored()} ${reason === 'conflict' ? PLACES[before].newer() : PLACES[before].stuck()}`, { problem: !left });
        }
        renderResults();
    },

    /** `revision`: the state the list showed when the visitor decided. */
    async forgetStored(id, place, revision) {
        const done = await erase(id, place, revision);
        if (!Object.values(places).some(({ view }) => view.count)) byId('ps-resume').hidden = true;
        if (done) say(PLACES[place].deleted());
        renderResults();
    },

    /** Everything on this device goes to the account, one after the other. */
    async moveToAccount() {
        await storeAll();
        if (!await app.unlock('device') || !await app.unlock('account')) return;
        let moved = 0;
        let problem = '';
        for (const { id, damaged } of storage.view.projects) {
            if (damaged) continue;
            const loaded = await storage.load(id);
            if (!loaded.ok) {
                problem = problemOf(loaded.reason, 'device');
                continue;
            }
            const result = await account.save(loaded.project, { again: true });
            if (!result.ok) {
                problem = problemOf(result.reason, 'account');
                // One project may be too large or exist twice. Anything else concerns all of them.
                if (['conflict', 'toolarge'].includes(result.reason)) continue;
                break;
            }
            AREAS.map((mode) => slots[mode]).filter((entry) => entry.stored === 'device' && entry.history.current.id === id)
                .forEach((entry) => { entry.stored = 'account'; });
            const { ok, reason } = await storage.remove(id);
            if (ok) moved += 1;
            else problem = reason === 'conflict' ? PLACES.device.newer() : PLACES.device.stuck();
        }
        renderResults();
        const text = fill(gettext('Moved to your account: {count}.'), { count: moved });
        say(problem ? `${text} ${gettext('The rest is still on this device.')} ${problem}` : text, { problem: Boolean(problem) });
    },

    /** The extra password for the account. */
    async protectAccount() {
        await storeAll();
        const { state, locked } = await account.refresh();
        if (state !== 'open' || locked) {
            if (state !== 'open') say(problemOf(state, 'account'), { problem: true });
            renderResults();
            return;
        }
        const done = await askPassword(true, PASSWORD_TEXTS.account.create(), async (password) => {
            const result = await account.protect(password);
            // The password counts as soon as the account knows it. The rest can be finished later.
            return result.ok || (account.view.locked && account.view.state === 'open') ? null : problemOf(result.reason, 'account');
        });
        if (done) sayProtected();
        renderResults();
    },

    async protectRest() {
        await storeAll();
        if (!await app.unlock('account')) return;
        await account.protectRest();
        sayProtected();
        renderResults();
    },

    async unprotectAccount() {
        await storeAll();
        if (!await app.unlock('account')) return;
        if (!await ask(gettext('Remove the extra password?'),
            gettext('Signing in is then enough to open the projects in your account. They are still stored encrypted, but MentoroAI holds the key.'),
            [{ key: 'remove', label: gettext('Remove password') }])) return;
        const { ok, reason } = await account.unprotect();
        say(ok ? gettext('The extra password is removed.')
            : `${gettext('The extra password could not be removed completely. Try again.')} ${problemOf(reason, 'account')}`, { problem: !ok });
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

    async openStored(id, place) {
        const { ok, project, reason } = await places[place].load(id);
        if (!ok) {
            say(reason === 'damaged' ? gettext('The stored project is damaged and cannot be opened.') : problemOf(reason, place), { problem: true });
            await places[place].refresh();
            renderResults();
        } else if (await app.openProject(project, { stored: place })) {
            byId('ps-resume').hidden = true;
            say(gettext('Project opened.'));
        }
    },
};

function sayProtected() {
    const rest = account.view.unprotected;
    say(rest ? gettext('The extra password is set, but some projects are not protected with it yet. Try again under "Stored in your account".')
        : gettext('The projects in your account are protected with your extra password.'), { problem: Boolean(rest) });
}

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
async function store(entry, { again = false, place = entry.stored } = {}) {
    const { current } = entry.history;
    if (!again && (!entry.stored || current === entry.safe)) return Boolean(entry.stored);
    const { ok, reason } = await places[place].save(current, { again });
    // Moved or deleted on purpose while this was on its way: nothing to report.
    if (!again && entry.stored !== place) return false;
    if (ok) {
        entry.safe = current;
        entry.stored = place;
        if (retrying && place === 'account') {
            clearTimeout(retrying);
            retrying = null;
            say(gettext('Your account can be reached again. Everything is stored.'));
        }
        return true;
    }
    // The connection comes back. Until then the page counts as not stored, so leaving asks.
    if (reason === 'offline' && entry.stored === place) {
        if (!retrying) say(gettext('Your account cannot be reached. The latest changes are not stored yet; the page keeps trying.'), { problem: true });
        clearTimeout(retrying);
        retrying = setTimeout(storeAll, RETRY_PAUSE);
        return false;
    }
    say(problemOf(reason, place), { problem: true });
    // Moving failed, so the project stays where it is.
    if (entry.stored && entry.stored !== place && reason !== 'conflict') return false;
    if (reason === 'conflict') separate(entry);
    else {
        entry.stored = false;
        entry.safe = null;
    }
    renderResults();
    return false;
}

/** A newer state is stored. The same work under a new id can be stored beside it. */
function separate(entry) {
    const id = crypto.randomUUID();
    entry.history.rewrite((project) => ({ ...project, id }));
    entry.stored = false;
    entry.safe = null;
}

function storeAll() {
    clearTimeout(storing);
    return Promise.all(AREAS.map((mode) => store(slots[mode])));
}

/** Delete one project from a place, or all. An open one is only "not stored" once it is really gone. */
async function erase(id, place, revision) {
    const affected = AREAS.map((mode) => slots[mode]).filter((entry) => entry.stored === place && (!id || entry.history.current.id === id));
    // First, so that no save that is still waiting brings it back.
    affected.forEach((entry) => { entry.stored = false; });
    // An open project counts as this page knows it, any other one as the list showed it.
    const { ok, reason } = id ? await places[place].remove(id, affected.length ? undefined : revision) : await places[place].clear();
    if (reason === 'conflict') {
        affected.forEach(separate);
        say(PLACES[place].newer(), { problem: true });
        return false;
    }
    affected.forEach((entry) => {
        entry.stored = ok ? false : place;
        // From now on only this page has it, so leaving asks again.
        if (ok) entry.safe = null;
    });
    if (!ok) say(place === 'device' && reason === 'damaged' ? problemOf(reason, place) : PLACES[place].stuck(), { problem: true });
    return ok;
}

/** Another tab or device changed what is stored. */
async function follow(place) {
    const { state } = await places[place].refresh();
    // Without an answer from the account nothing is known about it.
    const gone = place === 'account' && !['open', 'locked'].includes(state) ? []
        : AREAS.map((mode) => slots[mode]).filter((entry) => entry.stored === place && !places[place].has(entry.history.current.id));
    gone.forEach((entry) => {
        entry.stored = false;
        entry.safe = null;
    });
    if (gone.length) say(problemOf('deleted', place), { problem: true });
    renderResults();
    if (place === 'account' && state === 'open') await Promise.all(AREAS.map((mode) => catchUp(mode)));
}

/** Show the newer state from another device, unless something was written here since. Then the next save says so. */
async function catchUp(mode) {
    const entry = slots[mode];
    const before = entry.history.current;
    if (entry.stored !== 'account' || isUnsaved(entry) || !account.isOutdated(before.id)) return;
    const { ok, project, accept } = await account.peek(before.id);
    if (!ok || project.mode !== mode || slots[mode] !== entry || entry.stored !== 'account' || entry.history.current !== before || isUnsaved(entry)) return;
    accept();
    entry.history.push(project);
    entry.safe = project;
    say(gettext('This project was changed on another device. You now see the latest state; "Undo" brings the previous one back.'));
    renderAll();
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

/** Offer to keep the work before a link or a form of the header leaves the page. */
async function mayLeave() {
    await storeAll();
    const entries = unsaved();
    if (!entries.length) return true;
    const changed = entries.filter(isChanged);
    const answer = await ask(gettext('Leave the Prompt Studio?'), lossOf(entries, gettext('Your work is not stored and is lost when you leave this page.')), [
        ...(changed.length ? Object.keys(places).reverse().filter((place) => place === 'account' || storage.available())
            .map((place, index) => ({ key: place, label: PLACES[place].leave(), style: index ? 'btn-outline' : 'btn-primary' })) : []),
        { key: 'leave', label: gettext('Leave without storing') },
    ], gettext('Stay here'));
    if (answer in places) {
        if (!await app.unlock(answer)) return false;
        const results = await Promise.all(changed.map((entry) => store(entry, { again: true, place: answer })));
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

// Switching the language and signing out are forms in the header.
document.addEventListener('submit', async (event) => {
    const { target: form, submitter } = event;
    if (!form.closest('header') || leaving || !unsaved().length) return;
    event.preventDefault();
    if (await mayLeave()) {
        leaving = true;
        form.requestSubmit(submitter);
    }
});

window.addEventListener('beforeunload', (event) => {
    if (leaving || !unsaved().length) return;
    event.preventDefault();
});
// Encrypting takes a moment, which a closing page may not have. Hiding comes first.
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') storeAll();
    else if (account) follow('account');
});
window.addEventListener('online', () => {
    if (retrying) storeAll();
});
window.addEventListener('storage', (event) => {
    if (event.key === STORAGE_KEY || event.key === null) follow('device');
});

// -- start --------------------------------------------------------------

async function start() {
    let next = areaFromHash();
    if (data.template) {
        const { title, text, tool } = data.template;
        const project = startImproving({ ...fresh('improve'), name: title }, text);
        slots.improve = newSlot(tool ? changeTool(project, tool) : project);
        next = 'improve';
    } else if (data.tool) {
        AREAS.forEach((mode) => {
            slots[mode] = newSlot(changeTool(fresh(mode), data.tool));
        });
    }
    if (data.template || data.tool || data.templateMissing || data.toolMissing) {
        // Back to the plain address: reloading or switching the language must
        // not fetch the template again over the visitor's own text.
        history.replaceState(null, '', location.pathname + (next === 'improve' ? '#improve' : location.hash));
        document.querySelectorAll('header input[name="next"]').forEach((next) => { next.value = next.value.split('?')[0]; });
    }
    await storage.refresh();
    byId('ps-loading').remove();
    root.hidden = false;
    showView('edit');
    show(next);

    if (data.templateMissing) say(gettext('This template is not available. You can start with an empty prompt.'), { problem: true });
    else if (data.toolWithoutPrompts) say(gettext('This tool takes no prompts. You can write a prompt for another tool.'), { problem: true });
    else if (data.toolMissing) say(gettext('This tool is not in the catalogue. The prompt stays independent of a tool.'), { problem: true });
    else if (data.template) say(fill(gettext('Copy of "{title}". The published template stays unchanged.'), { title: data.template.title }));

    // The editor does not wait for the network.
    if (account) {
        await account.refresh();
        renderResults();
    }
    const filled = Object.keys(places).filter((place) => places[place].view.count);
    if (filled.length) {
        byId('ps-resume-text').textContent = filled.map((place) => PLACES[place].count(places[place].view.count)).join(' ');
        byId('ps-resume').hidden = false;
        byId('ps-resume-open').addEventListener('click', async () => {
            // With projects in both places, the list shows which one to unlock.
            if (filled.length === 1 && !await app.unlock(filled[0])) return;
            byId('ps-files').open = true;
            byId('ps-files').scrollIntoView();
            byId('ps-files').querySelector('summary').focus();
        });
    }
}

start();
