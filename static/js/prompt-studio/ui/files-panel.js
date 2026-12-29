// Name, storage on this device or in the account, download and import.

import { compose } from '../compose.js';
import { fill, gettext, ngettext } from '../i18n.js';
import { LIMITS } from '../model.js';
import { exportProject, fileName, ImportError, importProject } from '../transfer.js';
import { button, h, iconButton, replaceContent } from './dom.js';
import { PLACES, problemOf } from './places.js';

const IMPORT_PROBLEMS = {
    'too-large': () => gettext('The file is larger than 20 MB.'),
    'not-json': () => gettext('This is not a project file. The content cannot be read.'),
    'other-format': () => gettext('This file does not come from the Prompt Studio.'),
    'newer-version': () => gettext('The file comes from a newer version of the Prompt Studio. Reload the page and try again.'),
    invalid: () => gettext('The project file is damaged or was changed. Nothing was imported.'),
};

function download(name, type, content) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const link = h('a', { href: url, download: name });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function createFilesPanel(app, container) {
    const usable = app.storage.available();

    function save(extension) {
        const { project } = app;
        const kinds = {
            txt: ['text/plain;charset=utf-8', () => compose(project, { filled: true }).text],
            md: ['text/markdown;charset=utf-8', () => compose(project, { filled: true }).text],
            json: ['application/json', () => exportProject(project)],
        };
        const [type, content] = kinds[extension];
        let text;
        try {
            text = content();
        } catch (error) {
            if (!(error instanceof ImportError)) throw error;
            app.say(error.code === 'too-large'
                ? gettext('The project is larger than 20 MB, so its file could not be opened again. Delete versions or test notes and try again.')
                : IMPORT_PROBLEMS.invalid(), { problem: true });
            return;
        }
        download(fileName(project, extension), type, text);
        if (extension === 'json') app.markSafe();
        app.say(gettext('File created. It stays on your device.'));
    }

    async function open(file) {
        if (!file) return;
        try {
            if (file.size > LIMITS.file) throw new ImportError('too-large');
            const project = importProject(await file.text());
            if (await app.openProject(project)) app.say(gettext('Project imported.'));
        } catch (error) {
            const known = error instanceof ImportError ? IMPORT_PROBLEMS[error.code] : IMPORT_PROBLEMS['not-json'];
            const place = error instanceof ImportError && error.path ? ` (${error.path})` : '';
            app.say(known() + place, { problem: true });
        }
    }

    function clearButton(place) {
        return button(PLACES[place].clear(), async () => {
            const answer = await app.ask(gettext('Delete all stored projects?'), PLACES[place].clearAsk(),
                [{ key: 'delete', label: gettext('Delete all'), style: 'btn-error' }]);
            if (answer) await app.forgetStored(null, place);
        }, { style: 'btn-ghost btn-sm', iconName: 'trash', id: place === 'account' ? 'ps-account-clear' : 'ps-stored-clear' });
    }

    function projectList(place, projects) {
        const format = new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: 'medium', timeStyle: 'short' });
        return h('ul', { class: 'ps-stored' }, projects.map(({ id, revision, name, updated, mode, damaged }) => {
            const title = damaged ? gettext('Damaged project') : name || gettext('Without a name');
            const date = Number.isNaN(Date.parse(updated)) ? '' : format.format(new Date(updated));
            const area = mode === 'improve' ? gettext('Improve') : gettext('Create');
            let open = null;
            if (app.isOpen(id, place)) open = h('span', { class: 'field-help' }, gettext('open'));
            else if (!damaged) {
                open = button(gettext('Open'), () => app.openStored(id, place),
                    { style: 'btn-outline btn-sm', 'aria-label': fill(gettext('Open "{name}"'), { name: title }) });
            }
            return h('li', {},
                h('div', {}, h('p', { class: 'font-medium' }, title),
                    damaged ? null : h('p', { class: 'field-help' }, [area, date].filter(Boolean).join(' · '))),
                h('div', { class: 'ps-inline' }, open,
                    iconButton(fill(gettext('Delete "{name}"'), { name: title }), 'trash', async () => {
                        const answer = await app.ask(fill(gettext('Delete "{name}"?'), { name: title }), PLACES[place].deleteAsk(),
                            [{ key: 'delete', label: gettext('Delete'), style: 'btn-error' }]);
                        if (answer) await app.forgetStored(id, place, revision);
                    })));
        }));
    }

    const lockedNote = (count) => h('p', { class: 'field-help' }, fill(ngettext('{count} project, encrypted.', '{count} projects, encrypted.', count), { count }));

    function deviceList() {
        const { state, count, projects } = app.storage.view;
        const heading = h('h3', { class: 'font-medium' }, PLACES.device.heading());
        if (state === 'damaged') return h('div', {}, heading, h('p', { class: 'field-help' }, problemOf('damaged', 'device')), clearButton('device'));
        if (!count) return null;
        const move = app.account && ['open', 'locked'].includes(app.account.view.state)
            ? button(gettext('Move all to my account'), () => app.moveToAccount(), { style: 'btn-outline btn-sm', id: 'ps-move' }) : null;
        if (state === 'locked') {
            return h('div', {}, heading, lockedNote(count),
                h('div', { class: 'ps-inline' }, button(gettext('Unlock'), () => app.unlock(), { style: 'btn-outline btn-sm', id: 'ps-unlock' }), move, clearButton('device')));
        }
        return h('div', {}, heading, projectList('device', projects), h('div', { class: 'ps-inline' }, move, clearButton('device')));
    }

    function accountList() {
        if (!app.account) return null;
        const { state, count, projects, locked, unprotected } = app.account.view;
        const heading = h('h3', { class: 'font-medium' }, PLACES.account.heading());
        if (state === 'locked') {
            return h('div', {}, heading, lockedNote(count),
                h('div', { class: 'ps-inline' },
                    button(gettext('Unlock'), () => app.unlock('account'), { style: 'btn-outline btn-sm', id: 'ps-account-unlock' }), clearButton('account')));
        }
        if (state !== 'open') {
            return h('div', {}, heading, h('p', { class: 'field-help' }, problemOf(state, 'account')),
                state === 'offline' ? button(gettext('Try again'), async () => {
                    await app.account.refresh();
                    app.redraw();
                }, { style: 'btn-outline btn-sm', id: 'ps-account-retry' }) : null);
        }
        const protection = locked ? [
            h('p', { class: 'field-help' }, unprotected
                ? fill(ngettext('{count} project is not protected with your extra password yet.', '{count} projects are not protected with your extra password yet.', unprotected), { count: unprotected })
                : gettext('Protected with your extra password. MentoroAI stores only what your browser has encrypted.')),
            h('div', { class: 'ps-inline' },
                unprotected ? button(gettext('Protect the rest'), () => app.protectRest(), { style: 'btn-outline btn-sm', id: 'ps-protect-rest' }) : null,
                button(gettext('Remove extra password'), () => app.unprotectAccount(), { style: 'btn-ghost btn-sm', id: 'ps-unprotect' })),
        ] : [
            h('p', { class: 'field-help' }, gettext('Only you see these projects after signing in. They are stored encrypted, but MentoroAI holds the key. With an extra password, your browser encrypts them before they are sent.')),
            h('div', { class: 'ps-inline' }, button(gettext('Add an extra password'), () => app.protectAccount(), { style: 'btn-outline btn-sm', id: 'ps-protect' })),
        ];
        return h('div', {}, heading,
            count ? projectList('account', projects) : h('p', { class: 'field-help' }, gettext('Nothing is stored in your account yet.')),
            count ? clearButton('account') : null, protection);
    }

    const deviceHelp = () => (usable
        ? gettext('Only in this browser, with all versions and notes, until you delete it. It is encrypted with a password you choose.')
        : gettext('This browser does not allow storage here. Everything else works; download the project to keep it.'));

    /** Only the device to choose from: a tick. The state follows once the project is stored. */
    function deviceChoice() {
        const hint = app.accountHint;
        return h('div', {},
            h('label', { class: 'ps-check' }, h('input', { type: 'checkbox', class: 'checkbox checkbox-sm', id: 'ps-store', checked: Boolean(app.storedIn()), disabled: !usable,
                onchange: async (event) => {
                    const wanted = event.target.checked;
                    event.target.checked = Boolean(app.storedIn());
                    await app.setStored(wanted ? 'device' : false);
                } }), gettext('Store this project on this device')),
            h('p', { class: 'field-help' }, deviceHelp()),
            hint ? h('p', { class: 'field-help' }, gettext('If you like, your projects can also be stored in your MentoroAI account, without an extra password and on all your devices.'), ' ',
                h('a', { class: 'link', id: 'ps-account-link', href: hint.settings || hint.login }, hint.settings ? gettext('Switch it on in my account') : gettext('Sign in'))) : null);
    }

    function placeChoice() {
        const option = (place, label, help, disabled = false) => {
            const id = `ps-place-${place || 'none'}`;
            return h('div', {},
                h('label', { class: 'ps-check' }, h('input', { type: 'radio', class: 'radio radio-sm', name: 'ps-place', id, value: place || 'none', disabled,
                    checked: app.storedIn() === place, 'aria-describedby': `${id}-help`,
                    onchange: async () => {
                        // Shows where the project is until the other place has it.
                        document.getElementById(`ps-place-${app.storedIn() || 'none'}`).checked = true;
                        await app.setStored(place);
                    } }), label),
                h('p', { class: 'field-help', id: `${id}-help` }, help));
        };
        return h('fieldset', { class: 'ps-places' }, h('legend', { class: 'field-label' }, gettext('Where should this project be stored?')),
            option(false, gettext('Nowhere'), gettext('It exists only on this page until you leave it.')),
            option('account', gettext('In my account'), gettext('On all your devices after signing in, with all versions and notes, until you delete it.')),
            option('device', gettext('On this device'), deviceHelp(), !usable));
    }

    function build() {
        const { project } = app;
        const empty = !compose(project).text;
        const input = h('input', { id: 'ps-import', type: 'file', accept: '.json,application/json', class: 'file-input w-full',
            onchange: async (event) => {
                await open(event.target.files[0]);
                event.target.value = '';
            } });
        return [
            h('div', { class: 'ps-field' }, h('label', { htmlFor: 'ps-name', class: 'field-label' }, gettext('Name of the project')),
                h('input', { id: 'ps-name', type: 'text', class: 'input w-full', maxlength: LIMITS.line, autocomplete: 'off', value: project.name,
                    oninput: (event) => app.update((current) => ({ ...current, name: event.target.value }), 'name') })),
            app.account ? placeChoice() : deviceChoice(),
            accountList(),
            deviceList(),
            h('div', {}, h('h3', { class: 'font-medium' }, gettext('Download')),
                h('div', { class: 'ps-inline' },
                    button(gettext('Text (.txt)'), () => save('txt'), { style: 'btn-outline btn-sm', iconName: 'download', disabled: empty, id: 'ps-save-txt' }),
                    button(gettext('Markdown (.md)'), () => save('md'), { style: 'btn-outline btn-sm', iconName: 'download', disabled: empty, id: 'ps-save-md' }),
                    button(gettext('Project (.json)'), () => save('json'), { style: 'btn-outline btn-sm', iconName: 'download', id: 'ps-save-json' })),
                h('p', { class: 'field-help' }, gettext('The project file contains everything: fields, variables, versions and test notes.'))),
            h('div', { class: 'ps-field' }, h('label', { htmlFor: 'ps-import', class: 'field-label' }, gettext('Open a project file')), input,
                h('p', { class: 'field-help' }, gettext('The file is read in your browser and not uploaded.'))),
        ];
    }

    let last = null;
    return {
        render() {
            const state = JSON.stringify([app.project.id, app.storedIn(), app.storage.view, app.account?.view, !compose(app.project).text]);
            document.querySelector('[data-ps-stored-note]').textContent = app.storedIn() ? PLACES[app.storedIn()].note() : gettext('not stored');
            const name = document.getElementById('ps-name');
            if (state === last) {
                if (name && name.value !== app.project.name) name.value = app.project.name;
                return;
            }
            last = state;
            replaceContent(container, build());
        },
    };
}
