// Name, storage on this device, download and import.

import { compose } from '../compose.js';
import { fill, gettext, ngettext } from '../i18n.js';
import { LIMITS } from '../model.js';
import { exportProject, fileName, ImportError, importProject } from '../transfer.js';
import { button, h, iconButton, replaceContent } from './dom.js';

const IMPORT_PROBLEMS = {
    'too-large': () => gettext('The file is larger than 20 MB.'),
    'not-json': () => gettext('This is not a project file. The content cannot be read.'),
    'other-format': () => gettext('This file does not come from the Prompt Studio.'),
    'newer-version': () => gettext('The file comes from a newer version of the Prompt Studio. Reload the page and try again.'),
    invalid: () => gettext('The project file is damaged or was changed. Nothing was imported.'),
};

export const STORAGE_PROBLEMS = {
    conflict: () => gettext('This project was changed in another tab. Your state here is not stored; store it as a copy or download it.'),
    deleted: () => gettext('The stored project was deleted in another tab. It is not stored any more.'),
    password: () => gettext('This password does not fit the stored projects.'),
    locked: () => gettext('The stored projects are locked. Your state here is not stored.'),
    damaged: () => gettext('The stored data cannot be read. Nothing was overwritten. Delete everything stored to use the storage again.'),
    limit: () => gettext('There is no room for more projects. Delete one first.'),
    full: () => gettext('The storage of the browser is full. Download the project instead.'),
    unavailable: () => gettext('The browser does not allow storage. Download the project instead.'),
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

    function clearButton() {
        return button(gettext('Delete everything stored'), async () => {
            const answer = await app.ask(gettext('Delete all stored projects?'),
                gettext('All projects of the Prompt Studio are removed from this device.'),
                [{ key: 'delete', label: gettext('Delete all'), style: 'btn-error' }]);
            if (answer) await app.forgetStored();
        }, { style: 'btn-ghost btn-sm', iconName: 'trash', id: 'ps-stored-clear' });
    }

    function storedList() {
        const { state, count, projects } = app.storage.view;
        const heading = h('h3', { class: 'font-medium' }, gettext('Stored on this device'));
        if (state === 'damaged') return h('div', {}, heading, h('p', { class: 'field-help' }, STORAGE_PROBLEMS.damaged()), clearButton());
        if (!count) return null;
        if (state === 'locked') {
            return h('div', {}, heading,
                h('p', { class: 'field-help' }, fill(ngettext('{count} project, encrypted.', '{count} projects, encrypted.', count), { count })),
                h('div', { class: 'ps-inline' }, button(gettext('Unlock'), () => app.unlock(), { style: 'btn-outline btn-sm', id: 'ps-unlock' }), clearButton()));
        }
        const format = new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: 'medium', timeStyle: 'short' });
        return h('div', {}, heading,
            h('ul', { class: 'ps-stored' }, projects.map(({ id, name, updated, mode, damaged }) => {
                const title = damaged ? gettext('Damaged project') : name || gettext('Without a name');
                const date = Number.isNaN(Date.parse(updated)) ? '' : format.format(new Date(updated));
                const area = mode === 'improve' ? gettext('Improve') : gettext('Create');
                let open = null;
                if (app.isOpen(id)) open = h('span', { class: 'field-help' }, gettext('open'));
                else if (!damaged) {
                    open = button(gettext('Open'), () => app.openStored(id),
                        { style: 'btn-outline btn-sm', 'aria-label': fill(gettext('Open "{name}"'), { name: title }) });
                }
                return h('li', {},
                    h('div', {}, h('p', { class: 'font-medium' }, title),
                        damaged ? null : h('p', { class: 'field-help' }, [area, date].filter(Boolean).join(' · '))),
                    h('div', { class: 'ps-inline' }, open,
                        iconButton(fill(gettext('Delete "{name}"'), { name: title }), 'trash', async () => {
                            const answer = await app.ask(fill(gettext('Delete "{name}"?'), { name: title }),
                                gettext('It is removed from this device. An open project stays open until you leave the page.'),
                                [{ key: 'delete', label: gettext('Delete'), style: 'btn-error' }]);
                            if (answer) await app.forgetStored(id);
                        })));
            })),
            clearButton());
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
            h('div', {},
                h('label', { class: 'ps-check' }, h('input', { id: 'ps-store', type: 'checkbox', class: 'checkbox checkbox-sm', disabled: !usable,
                    checked: app.isStored(), onchange: async (event) => {
                        const wanted = event.target.checked;
                        // The box shows what is, not what was asked for.
                        event.target.checked = app.isStored();
                        await app.setStored(wanted);
                    } }), gettext('Store this project on this device')),
                h('p', { class: 'field-help' }, usable
                    ? gettext('Only in this browser, with all versions and notes, until you delete it. It is encrypted with a password you choose.')
                    : gettext('This browser does not allow storage here. Everything else works; download the project to keep it.'))),
            storedList(),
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
            const state = JSON.stringify([app.project.id, app.isStored(), app.storage.view, !compose(app.project).text]);
            document.querySelector('[data-ps-stored-note]').textContent = app.isStored() ? gettext('stored on this device') : gettext('not stored');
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
