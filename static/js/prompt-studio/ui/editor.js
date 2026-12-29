// The form: area of use, fields, target and the advanced tools.

import { blocksFor } from '../blocks.js';
import { sectionsOf } from '../compose.js';
import { FIELD_BY_KEY, GROUPS } from '../fields.js';
import { fill, gettext, ngettext } from '../i18n.js';
import {
    addSection, appendToField, changeProfile, changeTarget, changeTool, fieldToSection, fieldValue, LIMITS, moveSection, removeAt, replaceAt,
    setField, toggleSection, unusedFields,
} from '../model.js';
import { exampleFor, labelFor, PROFILES, profileOf } from '../profiles.js';
import { detectSections, splitIntoFields } from '../structure.js';
import { asksForModel, familiesFor, familyOf, MODES, OTHER, productOf, targetName } from '../targets.js';
import { isValidName } from '../variables.js';
import { button, foldable, h, iconButton, replaceContent, select } from './dom.js';

export const LEVEL_NAMES = {
    conflict: () => gettext('Attention'),
    missing: () => gettext('Missing'),
    recommended: () => gettext('Recommended'),
    optional: () => gettext('Optional'),
};

export const levelBadge = (level) => h('span', { class: `ps-level is-${level}` }, LEVEL_NAMES[level]());

export const fieldId = (key) => `ps-field-${key}`;

export function createEditor(app, container) {
    // Inputs that follow the project, for example after an undo.
    let bindings = [];
    let markers = new Map();
    // Small parts that depend on what is typed. They are redrawn on their own,
    // so that the field someone is typing in is never replaced.
    let live = [];
    let shape = null;

    function livePart(tag, attributes, build) {
        const host = h(tag, attributes);
        live.push({ host, build, last: undefined });
        return host;
    }

    /** Title of a foldable part with a note that follows the input. */
    function panel(id, title, note, children, options) {
        const element = foldable(id, title, '', children, options);
        element.querySelector('summary').append(livePart('span', { class: 'ps-fold-note' }, () => [note()]));
        return element;
    }

    /** Connect an input with a place in the project. `tag` joins quick changes to one undo step. */
    function bind(element, read, write, tag) {
        element.value = read(app.project);
        element.addEventListener('input', () => app.update((project) => write(project, element.value), tag));
        bindings.push({ element, read });
        return element;
    }

    function textInput(id, label, read, write, { rows = 0, help = '', example = '', choices, marker, className = '', maxlength } = {}) {
        const describedBy = [help && `${id}-help`, marker && `${id}-mark`].filter(Boolean).join(' ');
        const shared = {
            id, placeholder: example ? fill(gettext('e.g. {example}'), { example }) : '', 'aria-describedby': describedBy || undefined,
            maxlength: maxlength || (rows ? LIMITS.text : LIMITS.line), autocomplete: 'off',
        };
        const input = rows
            ? h('textarea', { ...shared, class: 'textarea ps-textarea w-full', rows })
            : h('input', { ...shared, type: 'text', class: 'input w-full', list: choices ? `${id}-choices` : undefined });
        const mark = marker ? h('span', { id: `${id}-mark`, class: 'ps-mark' }) : null;
        if (mark) markers.set(marker, mark);
        return h(
            'div', { class: `ps-field ${className}` },
            h('div', { class: 'ps-label-row' }, h('label', { htmlFor: id, class: 'field-label' }, label), mark),
            bind(input, read, write, id),
            choices ? h('datalist', { id: `${id}-choices` }, choices.map((value) => h('option', { value }))) : null,
            help ? h('p', { id: `${id}-help`, class: 'field-help' }, help) : null,
        );
    }

    function fieldInput(key, className = '') {
        const field = FIELD_BY_KEY[key];
        const profile = profileOf(app.project);
        const rows = { line: 0, list: 3, text: field.wide || key === 'task' ? 5 : 3 }[field.kind];
        return textInput(
            fieldId(key), labelFor(field, profile), (project) => fieldValue(project, key), (project, value) => setField(project, key, value),
            {
                rows, help: field.help?.(), example: exampleFor(field, profile), choices: field.choices?.[app.project.promptLanguage],
                marker: key, className: `${rows ? 'is-wide' : ''} ${className}`,
            },
        );
    }

    /** Short fields stand side by side; one without a partner takes the whole line. */
    function fieldGrid(keys) {
        const isShort = (key) => FIELD_BY_KEY[key]?.kind === 'line';
        let run = 0;
        return h('div', { class: 'ps-fields' }, keys.map((key, index) => {
            if (!isShort(key)) {
                run = 0;
                return fieldInput(key);
            }
            run += 1;
            return fieldInput(key, run % 2 && !isShort(keys[index + 1]) ? 'is-wide' : '');
        }));
    }

    const countFilled = (keys) => keys.filter((key) => fieldValue(app.project, key).trim()).length;

    const filledNote = (count) => (count ? fill(ngettext('{count} entry', '{count} entries', count), { count }) : '');

    // -- target ---------------------------------------------------------

    /** What the tool decides, in words instead of inputs. Empty if it decides nothing. */
    function setByTool(target, mode) {
        const product = productOf(target);
        if (!product) return '';
        const vendor = product.families ? familyOf(target)?.vendor : '';
        if (product.mode === target.mode) {
            return vendor ? fill(gettext('Set to match the tool: {mode}, models from {vendor}.'), { mode: mode.label(), vendor })
                : fill(gettext('Set to match the tool: {mode}.'), { mode: mode.label() });
        }
        return vendor ? fill(gettext('Set to match the tool: models from {vendor}.'), { vendor }) : '';
    }

    function targetPanel() {
        const { target } = app.project;
        const change = (patch) => app.update((project) => changeTarget(project, patch));
        const mode = MODES.find(({ key }) => key === target.mode);
        const automatic = setByTool(target, mode);
        const tool = textInput('ps-target-product', gettext('AI tool'), (project) => project.target.product, changeTool,
            { example: 'ChatGPT', help: automatic });
        tool.querySelector('#ps-target-product').setAttribute('list', 'ps-tools');
        const inputs = [tool];
        if (productOf(target)?.mode !== target.mode) {
            inputs.push(select('ps-target-mode', gettext('Use as'), MODES.map(({ key, label }) => [key, label()]), target.mode,
                (value) => change({ mode: value })));
        }
        inputs.push(h('p', { class: 'field-help is-wide ps-first' }, mode.help()));
        if (asksForModel(target)) {
            const families = familiesFor(target.mode);
            const family = target.family === OTHER || families.some(({ key }) => key === target.family) ? target.family : '';
            inputs.push(select('ps-target-family', gettext('AI model'), [
                ['', gettext('Any model')], ...families.map(({ key, name, vendor }) => [key, `${name} (${vendor})`]),
                [OTHER, gettext('Other, enter name')],
            ], family, (value) => change({ family: value, model: '' })));
            if (family === OTHER || target.model) {
                inputs.push(textInput('ps-target-model', gettext('Name of the model'), (project) => project.target.model,
                    (project, value) => changeTarget(project, { model: value })));
            }
        }
        return panel('ps-target', gettext('Where will you use the prompt?'), () => targetName(app.project.target) || mode.label(), [
            h('p', { class: 'field-help ps-first' },
                gettext('Optional. The tool decides which tips you see. The prompt itself only changes for an API and for images.')),
            h('div', { class: 'ps-fields' }, inputs),
        ]);
    }

    // -- lists ----------------------------------------------------------

    function examplesPanel() {
        const { examples } = app.project;
        const change = (index, patch) => (project) => ({ ...project, examples: replaceAt(project.examples, index, patch) });
        return foldable('ps-examples', gettext('Examples'), filledNote(examples.length), [
            h('p', { class: 'field-help ps-first' }, gettext('An input and the answer you want for it. Useful for format and tone.')),
            examples.map((_, index) => h('fieldset', { class: 'ps-entry' },
                h('legend', {}, fill(gettext('Example {number}'), { number: index + 1 })),
                h('div', { class: 'ps-fields' },
                    textInput(`ps-example-${index}-input`, gettext('Input'), (project) => project.examples[index]?.input ?? '',
                        (project, value) => change(index, { input: value })(project), { rows: 3 }),
                    textInput(`ps-example-${index}-output`, gettext('Desired answer'), (project) => project.examples[index]?.output ?? '',
                        (project, value) => change(index, { output: value })(project), { rows: 3 })),
                iconButton(fill(gettext('Remove example {number}'), { number: index + 1 }), 'trash',
                    () => {
                        app.update((project) => ({ ...project, examples: removeAt(project.examples, index) }));
                        app.sayRemoved();
                    }))),
            examples.length < LIMITS.examples ? button(gettext('Add example'), () => {
                app.update((project) => ({ ...project, examples: [...project.examples, { input: '', output: '' }] }));
                document.getElementById(`ps-example-${examples.length}-input`)?.focus();
            }, { style: 'btn-outline', iconName: 'plus', id: 'ps-example-add' }) : null,
        ]);
    }

    function sectionsPanel() {
        const { sections } = app.project;
        const place = (id) => app.project.sections.findIndex((section) => section.id === id);
        const write = (id, patch) => (project) => ({ ...project, sections: replaceAt(project.sections, place(id), patch) });
        const read = (id, name) => (project) => project.sections.find((section) => section.id === id)?.[name] ?? '';
        return foldable('ps-sections', gettext('Own sections'), filledNote(sections.length), [
            sections.map(({ id, title }, index) => h('div', { class: 'ps-entry' },
                h('div', { class: 'ps-fields' },
                    textInput(`ps-section-${id}-title`, gettext('Heading'), read(id, 'title'), (project, value) => write(id, { title: value })(project),
                        { className: 'is-wide' }),
                    textInput(`ps-section-${id}-text`, gettext('Text'), read(id, 'text'), (project, value) => write(id, { text: value })(project),
                        { rows: 4, className: 'is-wide' })),
                iconButton(fill(gettext('Remove section "{title}"'), { title: title || index + 1 }), 'trash',
                    () => {
                        app.update((project) => ({ ...project, sections: project.sections.filter((section) => section.id !== id) }));
                        app.sayRemoved();
                    }))),
            sections.length < LIMITS.sections ? button(gettext('Add section'), () => {
                app.update((project) => addSection(project));
                document.getElementById(`ps-section-${app.project.sections.at(-1).id}-title`)?.focus();
            }, { style: 'btn-outline', iconName: 'plus', id: 'ps-section-add' }) : null,
        ]);
    }

    function variablesPanel() {
        const { variables } = app.project;
        const at = (index, name) => (project) => project.variables[index]?.[name] ?? '';
        const write = (index, patch) => (project) => ({ ...project, variables: replaceAt(project.variables, index, patch) });
        const nameInput = h('input', { id: 'ps-variable-new', type: 'text', class: 'input', maxlength: 60, autocomplete: 'off',
            'aria-describedby': 'ps-variable-new-help', placeholder: gettext('topic') });
        const add = () => {
            const name = nameInput.value.trim().replace(/^\{\{\s*|\s*\}\}$/g, '');
            if (!isValidName(name)) {
                nameInput.setAttribute('aria-invalid', 'true');
                app.say(gettext('A name starts with a letter and has only letters, digits, "-" and "_".'), { problem: true });
                nameInput.focus();
                return;
            }
            app.update((project) => ({
                ...project, variables: [...project.variables, { name, meaning: '', example: '', value: '', required: true }],
            }));
            document.getElementById('ps-variable-new')?.focus();
        };
        nameInput.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            add();
        });
        return foldable('ps-variables', gettext('Variables'), filledNote(variables.length), [
            h('p', { class: 'field-help ps-first' },
                gettext('Write {{topic}} in any field. Here you give it a value and can use the prompt again with another one.')),
            variables.map((variable, index) => h('fieldset', { class: 'ps-entry' },
                h('legend', {}, h('code', {}, `{{${variable.name}}}`)),
                h('div', { class: 'ps-fields' },
                    textInput(`ps-variable-${index}-value`, gettext('Value'), at(index, 'value'), (project, value) => write(index, { value })(project),
                        { rows: 1, example: variable.example, className: 'is-wide' }),
                    textInput(`ps-variable-${index}-meaning`, gettext('Meaning'), at(index, 'meaning'),
                        (project, value) => write(index, { meaning: value })(project)),
                    textInput(`ps-variable-${index}-example`, gettext('Example value'), at(index, 'example'),
                        (project, value) => write(index, { example: value })(project)),
                    h('label', { class: 'ps-check is-wide' }, h('input', {
                        id: `ps-variable-${index}-required`, type: 'checkbox', class: 'checkbox checkbox-sm', checked: variable.required,
                        onchange: (event) => app.update(write(index, { required: event.target.checked })),
                    }), gettext('Needs a value before use'))),
                iconButton(fill(gettext('Remove variable {name}'), { name: variable.name }), 'trash',
                    () => {
                        app.update((project) => ({ ...project, variables: removeAt(project.variables, index) }));
                        app.sayRemoved();
                    }))),
            variables.length < LIMITS.variables ? h('div', {},
                h('label', { htmlFor: 'ps-variable-new', class: 'field-label' }, gettext('Name of a new variable')),
                h('div', { class: 'ps-inline' }, nameInput, button(gettext('Add'), add, { style: 'btn-outline', iconName: 'plus' })),
                h('p', { id: 'ps-variable-new-help', class: 'field-help' }, gettext('Letters, digits, "-" and "_".'))) : null,
        ]);
    }

    /** The values alone, for whoever only wants to fill in a template. */
    function valuesPanel() {
        return foldable('ps-variables', gettext('Fill in the placeholders'), '', [
            h('p', { class: 'field-help ps-first' }, gettext('Your entries replace the places in double curly braces in the prompt.')),
            h('div', { class: 'ps-fields' }, app.project.variables.map(({ name, meaning, example }, index) => textInput(
                `ps-variable-${index}-value`, name, (project) => project.variables[index]?.value ?? '',
                (project, value) => ({ ...project, variables: replaceAt(project.variables, index, { value }) }),
                { rows: 1, example, help: meaning, className: 'is-wide' },
            ))),
        ], { open: true });
    }

    function blocksPanel(keys) {
        const profile = profileOf(app.project);
        const { own, more } = blocksFor(profile, keys);
        const list = (blocks) => h('ul', { class: 'ps-blocks' }, blocks.map((block) => {
            const text = block.text[app.project.promptLanguage];
            const field = labelFor(FIELD_BY_KEY[block.field], profile);
            return h('li', {}, h('div', {},
                h('p', { class: 'font-medium' }, block.label()), h('p', { class: 'ps-block-text' }, text),
                h('p', { class: 'field-help' }, fill(gettext('Goes to: {field}'), { field }))),
            button(gettext('Insert'), () => {
                app.update((project) => appendToField(project, block.field, text));
                app.say(fill(gettext('Added to "{field}".'), { field }));
            }, { style: 'btn-outline btn-sm', id: `ps-block-${block.key}`, 'aria-label': fill(gettext('Insert "{name}"'), { name: block.label() }) }));
        }));
        return foldable('ps-blocks', gettext('Text blocks'), '', [
            h('p', { class: 'field-help ps-first' }, gettext('Each block is added to a field, where you can change it.')),
            list(own),
            more.length ? foldable('ps-blocks-more', gettext('More text blocks'), String(more.length), list(more)) : null,
        ]);
    }

    function orderPanel() {
        const sections = sectionsOf(app.project);
        if (sections.length < 2) return [];
        const visible = sections.map(({ key }) => key);
        const move = (key, direction) => app.update((project) => moveSection(project, key, direction, visible));
        return [foldable('ps-order', gettext('Order of the sections'), '', h('ol', { class: 'ps-order' }, sections.map(({ key, title, off }, index) => h(
            'li', { class: off ? 'is-off' : '' },
            h('label', { class: 'ps-check' }, h('input', {
                id: `ps-order-${key}-on`, type: 'checkbox', class: 'checkbox checkbox-sm', checked: !off,
                onchange: () => app.update((project) => toggleSection(project, key)),
            }), title),
            iconButton(fill(gettext('Move "{title}" up'), { title }), 'up', () => move(key, -1), { id: `ps-order-${key}-up`, disabled: index === 0 }),
            iconButton(fill(gettext('Move "{title}" down'), { title }), 'down', () => move(key, 1),
                { id: `ps-order-${key}-down`, disabled: index === sections.length - 1 }),
        ))))];
    }

    function unusedPanel() {
        const keys = unusedFields(app.project);
        if (!keys.length) return null;
        const profile = profileOf(app.project);
        return h('section', { class: 'ps-notice', 'aria-labelledby': 'ps-unused-title' },
            h('h3', { id: 'ps-unused-title', class: 'font-medium' }, gettext('Entries this area of use has no field for')),
            h('p', { class: 'field-help' }, gettext('They are still part of the prompt. Keep them as a section of your own, or remove them.')),
            h('ul', { class: 'ps-unused' }, keys.map((key) => {
                const label = labelFor(FIELD_BY_KEY[key], profile);
                return h('li', {},
                    h('p', {}, h('strong', {}, `${label}: `), fieldValue(app.project, key)),
                    h('div', { class: 'ps-inline' },
                        FIELD_BY_KEY[key].heading ? button(gettext('Keep as own section'),
                            () => {
                                const before = app.project;
                                app.update((project) => fieldToSection(project, key, FIELD_BY_KEY[key].heading[project.promptLanguage]));
                                if (app.project === before) {
                                    app.say(gettext('There is no room for another section of your own. Remove one first; the entry stays where it is.'), { problem: true });
                                }
                            },
                            { style: 'btn-outline btn-sm', 'aria-label': fill(gettext('Keep "{field}" as own section'), { field: label }) }) : null,
                        button(gettext('Remove'), () => {
                            app.update((project) => setField(project, key, ''));
                            app.sayRemoved();
                        },
                            { style: 'btn-ghost btn-sm', 'aria-label': fill(gettext('Remove "{field}"'), { field: label }) })));
            })));
    }

    // -- improving ------------------------------------------------------

    function splitNotice() {
        const found = detectSections(fieldValue(app.project, 'base')).parts.length;
        return found ? [h('div', { class: 'ps-notice' },
            h('p', {}, fill(ngettext('{count} section with a known heading was found.', '{count} sections with known headings were found.', found),
                { count: found })),
            button(gettext('Move into fields'), () => {
                app.update((project) => ({ ...splitIntoFields(project), level: 'advanced' }));
                app.say(gettext('Sections moved into fields. Everything else is still in the working version.'));
            }, { style: 'btn-outline btn-sm', id: 'ps-split' }))] : [];
    }

    function originalPanel() {
        return [
            foldable('ps-original', gettext('Original'), gettext('stays unchanged'), [
                h('pre', { class: 'ps-text', tabindex: 0, 'aria-label': gettext('Original') }, app.project.original),
                h('div', { class: 'ps-inline' },
                    button(gettext('Copy original'), () => app.copy(app.project.original), { style: 'btn-outline btn-sm', iconName: 'copy' }),
                    button(gettext('Back to the original'), () => app.backToOriginal(), { style: 'btn-ghost btn-sm', iconName: 'undo' })),
            ]),
            h('div', { class: 'ps-fields' }, fieldInput('base')),
            livePart('div', {}, splitNotice),
        ];
    }

    function pastePanel() {
        const input = h('textarea', { id: 'ps-paste', class: 'textarea ps-textarea w-full', rows: 10, maxlength: LIMITS.text, autocomplete: 'off',
            value: app.drafts.paste, oninput: (event) => { app.drafts.paste = event.target.value; } });
        return h('div', { class: 'ps-field is-wide' },
            h('label', { htmlFor: 'ps-paste', class: 'field-label' }, gettext('Your existing prompt')), input,
            h('div', { class: 'ps-inline' }, button(gettext('Check prompt'), () => {
                if (input.value.trim()) app.startImproving(input.value);
                else {
                    app.say(gettext('Paste a prompt first.'), { problem: true });
                    input.focus();
                }
            }, { style: 'btn-primary', id: 'ps-paste-start' })));
    }

    // -- all of it ------------------------------------------------------

    function build() {
        const { project } = app;
        const profile = profileOf(project);
        const improving = project.mode === 'improve';
        const settings = h('div', { class: 'ps-fields' },
            select('ps-profile', gettext('Area of use'), PROFILES.map(({ key, label }) => [key, label()]), project.profile, (key) => {
                app.update((current) => changeProfile(current, key));
            }),
            select('ps-prompt-language', gettext('Language of the prompt'), [['de', gettext('German')], ['en', gettext('English')]],
                project.promptLanguage, (value) => app.update((current) => ({ ...current, promptLanguage: value }))));
        if (improving && !project.original) return [settings, pastePanel()];

        const basic = improving ? profile.basic.filter((key) => key !== 'task') : profile.basic;
        const advanced = project.level === 'advanced' ? profile.advanced : [];
        const parts = [settings];
        if (project.free !== null) {
            parts.push(h('div', { class: 'ps-notice', role: 'note' },
                h('p', {}, gettext('You are editing the finished text freely. Changes in these fields have no effect until you return to the form.')),
                button(gettext('Return to the form'), () => app.leaveFreeText(), { style: 'btn-outline btn-sm', id: 'ps-free-leave' })));
        }
        const variables = [];
        if (advanced.length) variables.push(variablesPanel());
        else if (project.variables.length) variables.push(valuesPanel());
        // A template is there to be filled in, so that comes first.
        if (improving && project.variables.length) parts.push(...variables.splice(0));
        if (improving) {
            parts.push(...originalPanel(), panel('ps-add', gettext('Add information'), () => filledNote(countFilled(basic)), fieldGrid(basic),
                { open: countFilled(basic) > 0 }));
        } else parts.push(fieldGrid(basic));
        parts.push(unusedPanel(), targetPanel());
        if (advanced.length) {
            GROUPS.forEach(({ key, label }) => {
                const keys = advanced.filter((name) => FIELD_BY_KEY[name].group === key);
                if (keys.length) parts.push(panel(`ps-group-${key}`, label(), () => filledNote(countFilled(keys)), fieldGrid(keys)));
            });
            parts.push(examplesPanel(), sectionsPanel(), blocksPanel([...basic, ...advanced]), livePart('div', {}, orderPanel));
        }
        parts.push(...variables);
        if (!advanced.length && (project.examples.length || project.sections.length || countFilled(profile.advanced))) {
            parts.push(h('p', { class: 'field-help' },
                gettext('This prompt also contains entries from the advanced editor. They are kept and stay part of the text.')));
        }
        return parts;
    }

    /** Everything that decides which inputs exist. Typing does not change it. */
    function shapeOf(project) {
        return JSON.stringify([
            project.id, project.mode, project.level, project.profile, project.promptLanguage, Boolean(project.original), project.free !== null,
            project.target.mode, productOf(project.target)?.key, project.target.family, project.examples.length,
            project.sections.map(({ id }) => id), project.variables.map(({ name, required }) => [name, required]), unusedFields(project),
        ]);
    }

    return {
        render() {
            const next = shapeOf(app.project);
            if (next === shape) {
                bindings.forEach(({ element, read }) => {
                    const value = read(app.project);
                    if (element.value !== value) element.value = value;
                });
                return;
            }
            shape = next;
            bindings = [];
            markers = new Map();
            live = [];
            replaceContent(container, build());
        },
        /** The parts that follow the text; called a moment after the last key. */
        renderLive() {
            live.forEach((part) => {
                const children = part.build();
                // Compared as markup: most of the time nothing has changed.
                const next = h('div', {}, children).innerHTML;
                if (next === part.last) return;
                part.last = next;
                replaceContent(part.host, part.build());
            });
        },
        /** Show at each field what the check says about it. */
        mark(findings) {
            markers.forEach((element, key) => {
                const finding = findings.find((entry) => entry.field === key && entry.level !== 'optional');
                element.replaceChildren(...(finding ? [levelBadge(finding.level)] : []));
            });
        },
        /** Open what hides a field and go there. */
        reveal(key) {
            const empty = [...container.querySelectorAll('[id^="ps-variable-"][id$="-value"]')].find((input) => !input.value);
            const special = { variables: empty?.id || 'ps-variable-new', examples: 'ps-example-add', target: 'ps-target-mode' };
            const find = () => document.getElementById(special[key] || fieldId(key));
            if (!find()) {
                app.update((project) => ({ ...project, level: 'advanced' }));
            }
            const element = find();
            if (!element) return;
            for (let parent = element.closest('details'); parent; parent = parent.parentElement.closest('details')) parent.open = true;
            element.focus();
            element.scrollIntoView({ block: 'center' });
        },
    };
}
