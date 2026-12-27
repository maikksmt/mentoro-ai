// "Improve with another AI": text to copy, and a place for what comes back.

import { gettext } from '../i18n.js';
import { LIMITS } from '../model.js';
import { buildMetaPrompt, CRITERIA } from '../meta-prompt.js';
import { profileOf } from '../profiles.js';
import { compose } from '../compose.js';
import { button, h } from './dom.js';

export function createImprovePanel(app, container) {
    const chosen = new Set(['clarity', 'complete', 'contradictions']);
    const output = h('pre', { class: 'ps-text', tabindex: 0, 'aria-label': gettext('Order for the other AI') });
    const feedback = h('textarea', { id: 'ps-meta-feedback', class: 'textarea ps-textarea w-full', rows: 3, maxlength: LIMITS.text, autocomplete: 'off',
        oninput: () => { app.drafts.feedback = feedback.value; update(); } });
    const answer = h('textarea', { id: 'ps-meta-answer', class: 'textarea ps-textarea w-full', rows: 4, maxlength: LIMITS.text, autocomplete: 'off',
        oninput: () => { app.drafts.answer = answer.value; } });
    const copyButton = button(gettext('Copy order'), () => app.copy(output.textContent, {
        source: output, done: gettext('Order copied. Paste it into an AI tool of your choice.'),
    }), { style: 'btn-outline', iconName: 'copy', id: 'ps-meta-copy' });

    function update() {
        // Each area has its own.
        if (feedback.value !== app.drafts.feedback) feedback.value = app.drafts.feedback;
        if (answer.value !== app.drafts.answer) answer.value = app.drafts.answer;
        const sameLanguage = document.documentElement.lang === app.project.promptLanguage;
        const empty = !compose(app.project).text;
        output.textContent = empty ? '' : buildMetaPrompt(app.project, {
            criteria: [...chosen], feedback: feedback.value, area: sameLanguage ? profileOf(app.project).label() : '',
        });
        output.hidden = empty;
        copyButton.disabled = empty;
    }

    container.append(
        h('p', { class: 'field-help ps-first' },
            gettext('Rules cannot judge wording. Another AI can. This order contains your prompt; you decide whether and where you paste it.')),
        h('fieldset', { class: 'ps-criteria' }, h('legend', { class: 'field-label' }, gettext('What should it pay attention to?')),
            CRITERIA.map(({ key, label }) => h('label', { class: 'ps-check' }, h('input', {
                type: 'checkbox', class: 'checkbox checkbox-sm', checked: chosen.has(key),
                onchange: (event) => {
                    if (event.target.checked) chosen.add(key);
                    else chosen.delete(key);
                    update();
                },
            }), label()))),
        h('div', { class: 'ps-field' }, h('label', { htmlFor: 'ps-meta-feedback', class: 'field-label' }, gettext('Your feedback on earlier answers')), feedback),
        output, h('div', { class: 'ps-inline' }, copyButton),
        h('div', { class: 'ps-field' }, h('label', { htmlFor: 'ps-meta-answer', class: 'field-label' }, gettext('Revised prompt from the other AI')), answer,
            h('p', { class: 'field-help' }, gettext('It becomes the working version. The current state is kept as a version.'))),
        h('div', { class: 'ps-inline' }, button(gettext('Use as working version'), async () => {
            if (!answer.value.trim()) {
                app.say(gettext('Paste the revised prompt first.'), { problem: true });
                answer.focus();
            } else if (await app.useRevision(answer.value)) {
                app.drafts.answer = '';
                update();
            }
        }, { style: 'btn-outline', id: 'ps-meta-use' })),
    );

    return {
        render: update,
        useFeedback(text) {
            app.drafts.feedback = [feedback.value.trim(), text].filter(Boolean).join('\n\n');
            update();
            feedback.focus();
            feedback.scrollIntoView({ block: 'center' });
        },
    };
}
