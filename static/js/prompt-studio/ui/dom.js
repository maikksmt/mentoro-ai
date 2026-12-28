// Building and updating the page.
//
// Text always goes through `textContent` or `value`. Nothing in this folder
// writes markup: whatever a visitor types or imports stays text.

export const byId = (id) => document.getElementById(id);

const PROPERTIES = new Set(['value', 'checked', 'disabled', 'hidden', 'open', 'readOnly', 'htmlFor', 'selected']);

/** Create an element: `h('button', { class: 'btn', onclick }, 'Copy')`. */
export function h(tag, attributes = {}, ...children) {
    const element = document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => {
        if (value === undefined || value === null || value === false) return;
        if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
        else if (PROPERTIES.has(name)) element[name] = value;
        else element.setAttribute(name, value === true ? '' : value);
    });
    element.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
    return element;
}

/** An icon from the page's <template data-ps-icons>. */
export function icon(name) {
    const source = document.querySelector('[data-ps-icons]').content.querySelector(`[data-icon="${name}"]`);
    return source.firstElementChild.cloneNode(true);
}

export const button = (label, onclick, { style = 'btn-ghost', iconName, ...attributes } = {}) => h(
    'button', { type: 'button', class: `btn ${style} touch-target`, onclick, ...attributes }, iconName && icon(iconName), label,
);

export const iconButton = (label, iconName, onclick, attributes = {}) => h(
    'button', { type: 'button', class: 'btn btn-ghost btn-square ps-icon-button', 'aria-label': label, title: label, onclick, ...attributes },
    icon(iconName),
);

/**
 * Replace the content of `container` and put the focus back on the element
 * with the same id, with the cursor where it was.
 */
export function replaceContent(container, ...children) {
    const active = container.contains(document.activeElement) ? document.activeElement : null;
    const id = active?.id;
    const selection = active && 'selectionStart' in active && typeof active.selectionStart === 'number'
        ? [active.selectionStart, active.selectionEnd] : null;
    const opened = new Set([...container.querySelectorAll('details[open][id]')].map((element) => element.id));
    const closed = new Set([...container.querySelectorAll('details:not([open])[id]')].map((element) => element.id));
    container.replaceChildren(...children.flat(Infinity).filter(Boolean));
    container.querySelectorAll('details[id]').forEach((element) => {
        if (opened.has(element.id)) element.open = true;
        else if (closed.has(element.id)) element.open = false;
    });
    const again = id && byId(id);
    if (!again) return;
    again.focus({ preventScroll: true });
    if (selection && 'setSelectionRange' in again) again.setSelectionRange(...selection);
}

export function foldable(id, title, note, children, { open = false } = {}) {
    return h('details', { id, class: 'ps-fold', open }, h(
        'summary', {}, h('span', { class: 'ps-fold-title' }, title), note ? h('span', { class: 'ps-fold-note' }, note) : null,
    ), h('div', { class: 'ps-fold-body' }, children));
}

export function select(id, label, options, value, onchange) {
    return h('div', { class: 'ps-field' }, h('label', { htmlFor: id, class: 'field-label' }, label), h(
        'select', { id, class: 'select w-full', onchange: (event) => onchange(event.target.value) },
        options.map(([key, name]) => h('option', { value: key, selected: key === value }, name)),
    ));
}
