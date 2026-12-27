// Translations of the interface. The catalogue is loaded before the modules
// and in the language of the page; without it (unit tests, a failed request)
// the English source text is shown.

export const gettext = (text) => (globalThis.gettext ? globalThis.gettext(text) : text);

export const ngettext = (one, many, count) => (
    globalThis.ngettext ? globalThis.ngettext(one, many, count) : (count === 1 ? one : many)
);

/** Fill `{name}` in a translated text. Values are plain text, never markup. */
export const fill = (text, values) => text.replace(
    /\{(\w+)\}/g,
    (match, name) => (Object.hasOwn(values, name) ? String(values[name]) : match),
);
