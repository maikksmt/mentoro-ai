// The finished prompt: reading, comparing, copying, editing it freely.

import { compose } from '../compose.js';
import { diffLines } from '../diff.js';
import { fill, gettext } from '../i18n.js';
import { LIMITS } from '../model.js';
import { inspectVariables } from '../variables.js';
import { variableTexts } from '../compose.js';
import { button, byId, h, iconButton, replaceContent, select } from './dom.js';

/** Two texts as one, with removed and added lines marked by sign, colour and word. */
export function diffView(before, after, label) {
    const signs = { removed: ['−', gettext('Removed:')], added: ['+', gettext('Added:')], same: ['', ''] };
    const lines = diffLines(before, after);
    if (lines.every(({ type }) => type === 'same')) return h('p', { class: 'field-help' }, gettext('No difference.'));
    return h('div', { class: 'ps-diff', tabindex: 0, role: 'region', 'aria-label': label }, lines.map(({ type, text, parts }) => {
        const [sign, word] = signs[type];
        const tag = { removed: 'del', added: 'ins', same: 'div' }[type];
        return h(tag, { class: `ps-diff-line is-${type}` },
            h('span', { class: 'ps-diff-sign', 'aria-hidden': 'true' }, sign), word ? h('span', { class: 'sr-only' }, `${word} `) : null,
            h('span', {}, parts ? parts.map((part) => (part.changed ? h('mark', {}, part.text) : part.text)) : text || '\u00a0'));
    }));
}

export function createPreview(app, container) {
    let view = 'text';
    let filled = true;

    const missingNames = () => {
        const { project } = app;
        return inspectVariables(project.variables, variableTexts(project), [project.fields.material ?? '']).missing;
    };

    function copyPrompt() {
        const { text } = compose(app.project, { filled: true });
        const missing = missingNames().map((name) => `{{${name}}}`).join(', ');
        app.copy(text, {
            source: container.querySelector('[data-ps-output]'),
            done: missing ? fill(gettext('Copied, but still without a value: {names}'), { names: missing }) : gettext('Prompt copied.'),
        });
    }

    function choice(name, options, current, onchoose, label) {
        return h('div', { class: 'ps-switch', role: 'group', 'aria-label': label }, options.map(([key, text]) => h(
            'button', { type: 'button', id: `ps-${name}-${key}`, 'aria-pressed': String(key === current), onclick: () => onchoose(key) }, text,
        )));
    }

    function output(result) {
        const names = { system: gettext('Permanent instructions'), user: gettext('Single request') };
        const several = app.project.target.mode === 'api' && !result.free;
        return h('div', { 'data-ps-output': '' }, result.messages.map(({ role, text, sections }) => h('section', { class: 'ps-message-part' },
            several ? h('div', { class: 'ps-part-head' }, h('h3', {}, names[role]),
                button(gettext('Copy'), () => app.copy(text), { style: 'btn-outline btn-sm', 'aria-label': fill(gettext('Copy "{title}"'), { title: names[role] }) })) : null,
            sections.length > 1
                ? sections.map((section) => h('div', { class: 'ps-part' }, h('pre', { class: 'ps-text' }, section.rendered),
                    iconButton(fill(gettext('Copy "{title}"'), { title: section.title || gettext('Text') }), 'copy',
                        () => app.copy(section.rendered, { done: gettext('Section copied.') }))))
                : h('pre', { class: 'ps-text' }, text))));
    }

    function freeEditor() {
        const input = h('textarea', { id: 'ps-free', class: 'textarea ps-textarea is-free w-full', rows: 14, maxlength: LIMITS.text,
            'aria-label': gettext('Finished prompt, freely editable'), value: app.project.free, autocomplete: 'off' });
        input.addEventListener('input', () => app.update((project) => ({ ...project, free: input.value }), 'free'));
        return h('div', {}, h('p', { class: 'field-help ps-first' }, gettext('Free editing: this text replaces the form.')), input,
            button(gettext('Return to the form'), () => app.leaveFreeText(), { style: 'btn-outline btn-sm', id: 'ps-free-back' }));
    }

    function build() {
        const { project } = app;
        const template = compose(project);
        const hasVariables = project.variables.length > 0;
        const canCompare = project.mode === 'improve' && Boolean(project.original);
        if (!canCompare) view = 'text';
        const result = filled ? compose(project, { filled: true }) : template;
        const parts = [];
        if (canCompare) {
            parts.push(choice('view', [['text', gettext('Prompt')], ['diff', gettext('Compare with original')]], view,
                (key) => { view = key; app.redraw(); }, gettext('View')));
        }
        if (hasVariables && view === 'text' && project.free === null) {
            parts.push(choice('filled', [['yes', gettext('With values')], ['no', gettext('Template')]], filled ? 'yes' : 'no',
                (key) => { filled = key === 'yes'; app.redraw(); }, gettext('Variables')));
        }
        if (view === 'diff') parts.push(diffView(project.original, template.text, gettext('Compare with original')));
        else if (project.free !== null) parts.push(freeEditor());
        else if (result.text) parts.push(output(result));
        else parts.push(h('p', { class: 'ps-empty' }, gettext('Your prompt appears here as soon as you write something.')));
        if (template.text && view === 'text') {
            parts.push(h('div', { class: 'ps-inline' },
                hasVariables ? button(gettext('Copy as template'), () => app.copy(template.text, { done: gettext('Template copied, with its placeholders.') }),
                    { style: 'btn-outline btn-sm', iconName: 'copy', id: 'ps-copy-template' }) : null,
                project.free === null ? button(gettext('Edit freely'), () => {
                    app.update((current) => ({ ...current, free: compose(current).text }));
                    byId('ps-free').focus();
                }, { style: 'btn-ghost btn-sm', iconName: 'edit', id: 'ps-free-start' }) : null,
                button(gettext('Save version'), () => app.saveVersion(), { style: 'btn-ghost btn-sm', iconName: 'version', id: 'ps-version-save' })));
        }
        if (template.text && project.free === null && view === 'text') {
            parts.push(h('div', { class: 'ps-fields ps-output-options' },
                select('ps-style', gettext('Structure'), [['structured', gettext('Sections with headings')], ['compact', gettext('Compact')]],
                    project.style, (value) => app.update((current) => ({ ...current, style: value }))),
                select('ps-output', gettext('Format'), [['markdown', 'Markdown'], ['plain', gettext('Plain text')]], project.output,
                    (value) => app.update((current) => ({ ...current, output: value })))));
        }
        return parts;
    }

    return {
        copyPrompt,
        render() {
            const typing = document.activeElement?.id === 'ps-free' && app.project.free !== null && view === 'text';
            if (!typing) {
                const top = container.scrollTop;
                replaceContent(container, build());
                container.scrollTop = top;
            }
            const empty = !compose(app.project).text;
            document.querySelectorAll('[data-ps-copy]').forEach((element) => { element.disabled = empty; });
        },
    };
}
