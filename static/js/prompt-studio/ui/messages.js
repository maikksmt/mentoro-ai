// Status messages, the clipboard and the one dialog.

import { fill, gettext } from '../i18n.js';
import { PASSWORD_LENGTH } from '../storage.js';
import { byId, button, h, icon } from './dom.js';

let timer;

/** Say what happened. Problems stay until they are closed. */
export function say(text, { problem = false } = {}) {
    const area = byId('ps-status');
    clearTimeout(timer);
    const close = () => area.replaceChildren();
    area.replaceChildren(h(
        'div', { class: `ps-message ${problem ? 'is-problem' : ''}` }, icon(problem ? 'warning' : 'check'), h('span', {}, text),
        h('button', { type: 'button', class: 'btn btn-ghost btn-square', 'aria-label': gettext('Close'), onclick: close }, icon('close')),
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

/**
 * Ask for the password of the storage. `create` chooses a new one. `submit`
 * gets it and answers with a problem to show, or with null. Resolves with
 * whether that worked. There is no form: a form could be sent.
 */
export function askPassword(create, submit) {
    const dialog = byId('ps-dialog');
    return new Promise((resolve) => {
        let done = false;
        const input = (id, label) => {
            const element = h('input', { id, type: 'password', class: 'input w-full', autocomplete: create ? 'new-password' : 'current-password',
                'aria-describedby': 'ps-password-problem', onkeydown: (event) => {
                    if (event.key !== 'Enter' || event.isComposing) return;
                    event.preventDefault();
                    confirm();
                } });
            return { element, field: h('div', { class: 'ps-field mt-4' }, h('label', { htmlFor: id, class: 'field-label' }, label), element) };
        };
        const password = input('ps-password', gettext('Password'));
        const again = create ? input('ps-password-again', gettext('Repeat the password')) : null;
        const problem = h('p', { id: 'ps-password-problem', class: 'ps-password-problem', role: 'alert' });
        const ok = button(create ? gettext('Set password and store') : gettext('Unlock'), () => confirm(), { style: 'btn-primary', id: 'ps-password-ok' });
        const refuse = (text, { element } = password) => {
            problem.textContent = text;
            element.setAttribute('aria-invalid', 'true');
            element.focus();
        };
        async function confirm() {
            if (ok.disabled) return;
            const { value } = password.element;
            [password, again].forEach((entry) => entry?.element.removeAttribute('aria-invalid'));
            if (create && [...value].length < PASSWORD_LENGTH) {
                refuse(fill(gettext('Use at least {count} characters, for example several words.'), { count: PASSWORD_LENGTH }));
                return;
            }
            if (create && again.element.value !== value) {
                refuse(gettext('The two entries are different.'), again);
                return;
            }
            problem.textContent = gettext('One moment …');
            ok.disabled = true;
            const answer = await submit(value);
            ok.disabled = false;
            if (answer) refuse(answer);
            else {
                done = true;
                dialog.close();
            }
        }
        const show = h('label', { class: 'ps-check mt-2' }, h('input', { type: 'checkbox', class: 'checkbox checkbox-sm', id: 'ps-password-show',
            onchange: (event) => [password, again].forEach((entry) => { if (entry) entry.element.type = event.target.checked ? 'text' : 'password'; }) }),
        gettext('Show password'));
        dialog.replaceChildren(h(
            'div', { class: 'modal-box' },
            h('h2', { id: 'ps-dialog-title', class: 'section-title' }, create ? gettext('Choose a password for your projects') : gettext('Unlock your stored projects')),
            h('p', { class: 'mt-2' }, create
                ? gettext('Your projects are encrypted with it before they are stored in this browser. It is not saved anywhere: without it nobody can open them again, and we cannot reset it.')
                : gettext('Enter the password you chose for this browser. If you have forgotten it, you can only delete the stored projects.')),
            password.field, again?.field, show, problem,
            h('div', { class: 'ps-dialog-actions' }, ok, button(gettext('Cancel'), () => dialog.close(), { id: 'ps-password-cancel' })),
        ));
        dialog.addEventListener('close', () => {
            // The password does not stay behind in the page.
            dialog.replaceChildren();
            resolve(done);
        }, { once: true });
        dialog.showModal();
        password.element.focus();
    });
}
