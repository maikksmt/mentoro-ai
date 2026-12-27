// Saved versions, comparing them and notes about trying them out.

import { compose, sectionsOf } from '../compose.js';
import { diffSections } from '../diff.js';
import { fill, gettext, ngettext } from '../i18n.js';
import { createProject, LIMITS } from '../model.js';
import { targetName } from '../targets.js';
import {
    addTest, emptyTest, isFull, openVersion, RATING_VALUES, RATINGS, removeTest, removeVersion, renameVersion,
} from '../versions.js';
import { button, foldable, h, iconButton, replaceContent, select } from './dom.js';
import { diffView } from './preview.js';

const RATING_NAMES = {
    task: () => gettext('Task fulfilled'),
    facts: () => gettext('Facts correct'),
    relevance: () => gettext('Relevant'),
    format: () => gettext('Format as requested'),
};
const VALUE_NAMES = {
    '': () => gettext('not rated'), yes: () => gettext('Yes'), partly: () => gettext('Partly'), no: () => gettext('No'),
};
const CHANGE_NAMES = {
    added: () => gettext('Added'), changed: () => gettext('Changed'), removed: () => gettext('Removed'),
};

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

/** Whether a note holds more than what is filled in by itself. */
export const isStarted = ({ response, note, ratings }) => Boolean(response.trim() || note.trim() || Object.values(ratings).some(Boolean));

export function createVersionsPanel(app, container) {
    let compared = { from: '', to: '' };
    function formatDate(value, options) {
        // Noon, so that a day stays the same day everywhere.
        const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00` : value);
        return Number.isNaN(date.getTime()) ? '' : new Intl.DateTimeFormat(document.documentElement.lang, options).format(date);
    }

    // Notes that are being written, per version, until they are added.
    const draftOf = (id) => {
        const drafts = app.drafts.tests;
        if (!drafts.has(id)) drafts.set(id, { ...emptyTest(today()), system: targetName(app.project.target) });
        return drafts.get(id);
    };

    function testForm(version) {
        const draft = draftOf(version.id);
        const id = (name) => `ps-test-${version.id}-${name}`;
        const input = (name, label, rows, type = 'text') => h('div', { class: `ps-field ${rows ? 'is-wide' : ''}` },
            h('label', { htmlFor: id(name), class: 'field-label' }, label),
            h(rows ? 'textarea' : 'input', {
                id: id(name), class: rows ? 'textarea ps-textarea w-full' : 'input w-full', rows: rows || undefined, type: rows ? undefined : type,
                maxlength: rows ? LIMITS.text : LIMITS.line, max: type === 'date' ? '9999-12-31' : undefined, value: draft[name], autocomplete: 'off',
                oninput: (event) => { draft[name] = event.target.value; },
            }));
        return foldable(id('form'), gettext('Add a test note'), '', [
            h('p', { class: 'field-help ps-first' }, gettext('Try the prompt in your AI tool and note what you noticed. Nothing is run here.')),
            h('div', { class: 'ps-fields' },
                input('system', gettext('Tool or model')), input('date', gettext('Date'), 0, 'date'),
                input('response', gettext('Answer of the AI (optional)'), 4), input('note', gettext('What did you notice?'), 3),
                RATINGS.map((key) => select(id(key), RATING_NAMES[key](), RATING_VALUES.map((value) => [value, VALUE_NAMES[value]()]),
                    draft.ratings[key] || '', (value) => { draft.ratings = { ...draft.ratings, [key]: value }; }))),
            button(gettext('Add note'), () => {
                if (!isStarted(draft)) {
                    app.say(gettext('Write an observation or choose a rating first.'), { problem: true });
                    return;
                }
                if (version.tests.length >= LIMITS.tests) {
                    app.say(gettext('This version has no room for more notes. Delete one first.'), { problem: true });
                    return;
                }
                app.drafts.tests.delete(version.id);
                app.update((project) => addTest(project, version.id, draft));
                app.say(gettext('Note added.'));
            }, { style: 'btn-outline', id: id('add') }),
        ]);
    }

    function testNote(version, test) {
        const ratings = RATINGS.filter((key) => test.ratings[key]).map((key) => `${RATING_NAMES[key]()}: ${VALUE_NAMES[test.ratings[key]]()}`);
        return h('li', { class: 'ps-entry' },
            h('div', {},
                h('p', { class: 'font-medium' }, [test.system || gettext('Test'), formatDate(test.date, { dateStyle: 'medium' })].filter(Boolean).join(' · ')),
                ratings.length ? h('p', { class: 'field-help' }, ratings.join(' · ')) : null,
                test.note ? h('p', { class: 'ps-pre' }, test.note) : null,
                test.response ? h('details', { id: `ps-response-${test.id}` }, h('summary', { class: 'link' }, gettext('Answer of the AI')),
                    h('pre', { class: 'ps-text' }, test.response)) : null,
                test.note || ratings.length ? button(gettext('Use as feedback'), () => app.useFeedback(version, test, ratings),
                    { style: 'btn-ghost btn-sm', id: `ps-feedback-${test.id}` }) : null),
            iconButton(gettext('Delete note'), 'trash', () => {
                app.update((project) => removeTest(project, version.id, test.id));
                app.sayRemoved();
            }));
    }

    function versionEntry(version, index) {
        const name = version.name || fill(gettext('Version {number}'), { number: index + 1 });
        return h('li', { class: 'ps-version' },
            h('div', { class: 'ps-version-head' },
                h('div', { class: 'ps-field' },
                    h('label', { htmlFor: `ps-version-${version.id}`, class: 'sr-only' }, gettext('Name of the version')),
                    h('input', { id: `ps-version-${version.id}`, class: 'input w-full', type: 'text', maxlength: LIMITS.line, value: version.name,
                        placeholder: name, onchange: (event) => app.update((project) => renameVersion(project, version.id, event.target.value)) }),
                    h('p', { class: 'field-help' }, formatDate(version.created, { dateStyle: 'medium', timeStyle: 'short' }))),
                h('div', { class: 'ps-inline' },
                    button(gettext('Open'), () => {
                        const before = app.project;
                        app.update((project) => openVersion(project, version.id, gettext('Before opening a version')));
                        if (app.project === before) app.say(gettext('The list of versions is full. Delete one first, so that nothing is lost.'), { problem: true });
                        else app.say(fill(gettext('"{name}" is open. The previous state is kept as a version.'), { name }));
                    }, { style: 'btn-outline btn-sm', id: `ps-version-open-${version.id}`, 'aria-label': fill(gettext('Open "{name}"'), { name }) }),
                    button(gettext('Compare'), () => {
                        compared = { from: version.id, to: '' };
                        app.redraw();
                        document.getElementById('ps-compare-to')?.focus();
                    }, { style: 'btn-outline btn-sm', id: `ps-version-compare-${version.id}`, 'aria-label': fill(gettext('Compare "{name}"'), { name }) }),
                    iconButton(fill(gettext('Delete "{name}"'), { name }), 'trash', async () => {
                        const draft = app.drafts.tests.get(version.id);
                        const answer = version.tests.length || (draft && isStarted(draft)) ? await app.ask(fill(gettext('Delete "{name}"?'), { name }),
                            gettext('Its test notes are deleted, too.'), [{ key: 'delete', label: gettext('Delete'), style: 'btn-error' }]) : 'delete';
                        if (!answer) return;
                        app.drafts.tests.delete(version.id);
                        app.update((project) => removeVersion(project, version.id));
                        app.sayRemoved();
                    }))),
            version.tests.length ? h('ul', {}, version.tests.map((test) => testNote(version, test))) : null,
            testForm(version));
    }

    function comparison() {
        const { versions } = app.project;
        const from = versions.find(({ id }) => id === compared.from);
        if (!from) return null;
        const to = versions.find(({ id }) => id === compared.to);
        const nameOf = (version) => version.name || fill(gettext('Version {number}'), { number: versions.indexOf(version) + 1 });
        const current = gettext('Current state');
        const label = fill(gettext('From "{from}" to "{to}"'), { from: nameOf(from), to: to ? nameOf(to) : current });
        const changes = diffSections(sectionsOf(createProject(from.state)), sectionsOf(to ? createProject(to.state) : app.project));
        return h('section', { class: 'ps-comparison', 'aria-labelledby': 'ps-compare-title' },
            h('h3', { id: 'ps-compare-title', class: 'font-medium' }, label),
            h('div', { class: 'ps-inline' },
                select('ps-compare-to', gettext('Compare with'), [['', current], ...versions.filter((version) => version !== from).map((version) => [version.id, nameOf(version)])],
                    compared.to, (value) => { compared.to = value; app.redraw(); }),
                button(gettext('Close comparison'), () => { compared = { from: '', to: '' }; app.redraw(); }, { style: 'btn-ghost btn-sm' })),
            changes.length ? h('p', { class: 'field-help' }, changes.map(({ type, title }) => `${CHANGE_NAMES[type]()}: ${title}`).join(' · ')) : null,
            diffView(from.text, to ? to.text : compose(app.project).text, label));
    }

    function build() {
        const { versions } = app.project;
        return [
            h('p', { class: 'field-help ps-first' }, gettext('A version keeps the whole state of your work, so you can try variants and return to each of them.')),
            button(gettext('Save version'), () => app.saveVersion(), { style: 'btn-outline', iconName: 'version', id: 'ps-version-add',
                disabled: isFull(app.project) || !compose(app.project).text }),
            isFull(app.project) ? h('p', { class: 'field-help' }, gettext('The list of versions is full. Delete one to save another.')) : null,
            versions.length ? h('ol', { class: 'ps-versions' }, versions.map(versionEntry)) : null,
            comparison(),
        ];
    }

    let last = null;
    return {
        render() {
            const count = app.project.versions.length;
            document.querySelector('[data-ps-version-count]').textContent = count
                ? fill(ngettext('{count} version', '{count} versions', count), { count }) : '';
            // While someone types elsewhere only an open comparison changes.
            const state = [app.drafts, app.project.versions, compared.from, compared.to, compared.from && !compared.to ? app.project : null,
                Boolean(compose(app.project).text)];
            if (last && state.every((value, index) => value === last[index])) return;
            last = state;
            replaceContent(container, build());
        },
    };
}
