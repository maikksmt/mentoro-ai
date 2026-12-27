// Status messages, the clipboard and the one dialog.

import { gettext } from '../i18n.js';
import { byId, button, h, icon } from './dom.js';

let timer;

/** Say what happened. Problems stay until they are closed. */
export function say(text, { problem = false } = {}) {
    const area = byId('ps-status');
    clearTimeout(timer);
    const close = () => area.replaceChildren();
    area.replaceChildren(h(
        'div', { class: `ps-message ${problem ? 'is-problem' : ''}` }, icon(problem ? 'warning' : 'check'), h('span', {}, text),
        h('button', { type: 'button', class: 'btn btn-ghost btn-square btn-sm', 'aria-label': gettext('Close'), onclick: close }, icon('close')),
    ));
    if (!problem) timer = setTimeout(close, 6_000);
}

async function writeToClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        // Older browsers, or a page that may not use the clipboard.
        const focused = document.activeElement;
        const helper = h('textarea', { class: 'sr-only', readonly: true, 'aria-hidden': 'true', value: text });
        document.body.append(helper);
        helper.select();
        let done = false;
        try {
            done = document.execCommand('copy');
        } catch {
            done = false;
        }
        helper.remove();
        focused?.focus({ preventScroll: true });
        return done;
    }
}

/**
 * Copy and say so. The focus stays on the button. If the browser refuses,
 * `source` is selected, so that the keyboard shortcut works.
 */
export async function copy(text, { source, done = gettext('Copied.') } = {}) {
    if (await writeToClipboard(text)) {
        say(done);
        return true;
    }
    if (source) getSelection().selectAllChildren(source);
    say(source
        ? gettext('The browser does not allow copying. The text is selected: copy it with Ctrl+C or Cmd+C.')
        : gettext('The browser does not allow copying. Select the text and copy it yourself.'), { problem: true });
    return false;
}

/**
 * Ask before something is lost. `choices`: `[{ key, label, style }]`. Resolves
 * with the key, or with null when the visitor stays (Escape, "Cancel").
 */
export function ask(title, text, choices, cancel = gettext('Cancel')) {
    const dialog = byId('ps-dialog');
    return new Promise((resolve) => {
        let answer = null;
        const choose = (key) => {
            answer = key;
            dialog.close();
        };
        dialog.replaceChildren(h(
            'div', { class: 'modal-box' },
            h('h2', { id: 'ps-dialog-title', class: 'section-title' }, title),
            h('p', { class: 'mt-2' }, text),
            h('div', { class: 'ps-dialog-actions' },
                choices.map(({ key, label, style = 'btn-outline' }) => button(label, () => choose(key), { style })),
                button(cancel, () => choose(null))),
        ));
        dialog.addEventListener('close', () => resolve(answer), { once: true });
        dialog.showModal();
    });
}
