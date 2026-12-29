// The list of findings and the hints about the chosen target.

import { fill, gettext, ngettext } from '../i18n.js';
import { FIELD_BY_KEY } from '../fields.js';
import { isEmpty } from '../model.js';
import { applyFinding } from '../rules.js';
import { hintsFor } from '../targets.js';
import { labelFor, profileOf } from '../profiles.js';
import { button, byId, foldable, h, replaceContent } from './dom.js';
import { levelBadge } from './editor.js';

const ACTIONS = {
    declare: () => gettext('Add to the list'),
    mode: () => gettext('Change'),
    front: () => gettext('Put material first'),
    off: () => gettext('Leave out'),
};

export function createCheck(app, container) {
    // Suggestions the visitor has started to edit.
    const edited = new Map();

    const sourceLink = (url, name) => h('a', { href: url, target: '_blank', rel: 'noopener noreferrer', class: 'link' }, name);

    function finding(entry) {
        const id = `ps-finding-${entry.id.replace(/[^\w-]/g, '-')}`;
        const apply = (text) => {
            app.update((project) => applyFinding(project, entry, text));
            edited.delete(entry.id);
            app.say(gettext('Applied. You can undo it.'));
            byId('ps-check-title').focus();
        };
        const parts = [
            h('div', { class: 'ps-finding-head' }, levelBadge(entry.level), h('p', { class: 'font-medium' }, entry.title)),
            h('p', { class: 'field-help' }, entry.reason, entry.source ? [' ', sourceLink(entry.source, gettext('Source'))] : null),
            entry.question ? h('p', { class: 'field-help' }, entry.question) : null,
        ];
        const actions = [];
        if (entry.suggest) {
            const field = FIELD_BY_KEY[entry.field];
            const input = h('textarea', { id: `${id}-text`, class: 'textarea ps-textarea w-full', rows: 2, value: edited.get(entry.id) ?? entry.suggest,
                oninput: (event) => edited.set(entry.id, event.target.value) });
            parts.push(h('label', { htmlFor: `${id}-text`, class: 'field-label ps-suggest' },
                fill(gettext('Suggestion for "{field}"'), { field: labelFor(field, profileOf(app.project)) })), input);
            actions.push(button(gettext('Apply'), () => apply(input.value), { style: 'btn-outline btn-sm', id: `${id}-apply` }));
        } else if (entry.action) {
            actions.push(button(ACTIONS[entry.action.type](), () => apply(), { style: 'btn-outline btn-sm', id: `${id}-apply` }));
        }
        if (entry.field && !entry.suggest) {
            actions.push(button(gettext('Go to field'), () => app.reveal(entry.field), { style: 'btn-outline btn-sm', id: `${id}-go` }));
        }
        actions.push(button(gettext('Hide'), () => {
            app.update((project) => ({ ...project, dismissed: [...project.dismissed, entry.id] }));
            byId('ps-check-title').focus();
        }, { style: 'btn-ghost btn-sm', id: `${id}-hide`, 'aria-label': fill(gettext('Hide hint: {title}'), { title: entry.title }) }));
        return h('li', { class: 'ps-finding' }, parts, h('div', { class: 'ps-inline' }, actions));
    }

    function targetHints() {
        const hints = hintsFor(app.project.target);
        const names = [...new Set(hints.map(({ name }) => name))];
        return names.map((name) => {
            const own = hints.filter((hint) => hint.name === name);
            const { version, checked } = own[0];
            return h('section', { class: 'ps-hints' },
                h('h3', { class: 'font-medium' }, fill(gettext('Good to know about {name}'), { name })),
                h('ul', {}, own.map(({ text, source }) => h('li', {}, text, ' ', sourceLink(source, gettext('Source'))))),
                h('p', { class: 'field-help' }, fill(gettext('From the provider\'s documentation ({version}), checked on {date}.'),
                    { version, date: new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: 'medium' }).format(new Date(`${checked}T12:00`)) })));
        });
    }

    return {
        render(findings) {
            // Before the first word there is nothing to complain about.
            const count = isEmpty(app.project) ? 0 : findings.filter(({ level }) => level !== 'optional').length;
            document.querySelectorAll('[data-ps-count]').forEach((element) => { element.textContent = count ? String(count) : ''; });
            const waiting = isEmpty(app.project) && app.project.mode === 'improve';
            if (isEmpty(app.project)) {
                replaceContent(container, h('p', { class: 'ps-empty' }, waiting
                    ? gettext('Paste a prompt to see what is missing or unclear.')
                    : gettext('Hints appear here as soon as you write something.')), targetHints());
                return;
            }
            const main = findings.filter(({ level }) => level !== 'optional');
            const optional = findings.filter(({ level }) => level === 'optional');
            const hidden = app.project.dismissed.length;
            replaceContent(container,
                main.length ? h('ul', { class: 'ps-findings' }, main.map(finding))
                    : h('p', { class: 'ps-empty' }, gettext('The rules found nothing that is missing. Whether the prompt works shows when you try it.')),
                optional.length ? foldable('ps-optional', gettext('Optional'), fill(ngettext('{count} hint', '{count} hints', optional.length),
                    { count: optional.length }), h('ul', { class: 'ps-findings' }, optional.map(finding))) : null,
                targetHints(),
                hidden ? button(fill(ngettext('Show {count} hidden hint', 'Show {count} hidden hints', hidden), { count: hidden }),
                    () => app.update((project) => ({ ...project, dismissed: [] })), { style: 'btn-ghost btn-sm', id: 'ps-hidden-show' }) : null,
                h('p', { class: 'field-help' }, gettext('Checked by fixed rules, not by an AI. Rules find gaps; they do not understand your text.')));
        },
    };
}
