// Placeholders such as {{topic}}.
//
// Values are data: they are inserted once, from left to right, and what they
// contain is never looked at again. A value with "{{other}}" in it stays
// exactly that.

const PLACEHOLDER = /\{\{[ \t]*([\p{L}_][\p{L}\p{N}_-]{0,59})[ \t]*\}\}/gu;
const NAME = /^[\p{L}_][\p{L}\p{N}_-]{0,59}$/u;

export const isValidName = (name) => NAME.test(name);

/** Upper and lower case are the same variable, as people do not notice the difference. */
export const nameKey = (name) => name.normalize('NFC').toLocaleLowerCase('en');

/** Names used in the texts, each once, in order of appearance. */
export function usedNames(texts) {
    const found = new Map();
    texts.forEach((text) => {
        for (const [, name] of text.matchAll(PLACEHOLDER)) {
            if (!found.has(nameKey(name))) found.set(nameKey(name), name);
        }
    });
    return [...found.values()];
}

/** A function that fills in the values. Without a value the placeholder stays. */
export function filler(variables) {
    const values = new Map();
    variables.forEach(({ name, value }) => {
        if (value !== '' && !values.has(nameKey(name))) values.set(nameKey(name), value);
    });
    if (!values.size) return (text) => text;
    return (text) => text.replace(PLACEHOLDER, (match, name) => values.get(nameKey(name)) ?? match);
}

/**
 * What is wrong with the variables of a project. `texts` are those of the
 * prompt. Double braces in `data` (pasted code, for example) count as a use of
 * a declared variable, but never as a variable somebody forgot to declare.
 */
export function inspectVariables(variables, texts, data = []) {
    const used = usedNames(texts);
    const usedKeys = new Set([...used, ...usedNames(data)].map(nameKey));
    const declared = new Map();
    const duplicates = [];
    variables.forEach((variable) => {
        const key = nameKey(variable.name);
        if (declared.has(key)) duplicates.push(variable.name);
        else declared.set(key, variable);
    });
    return {
        used,
        duplicates,
        undeclared: used.filter((name) => !declared.has(nameKey(name))),
        unused: [...declared.values()].filter(({ name }) => !usedKeys.has(nameKey(name))).map(({ name }) => name),
        missing: [...declared.values()]
            .filter(({ name, required, value }) => required && value === '' && usedKeys.has(nameKey(name)))
            .map(({ name }) => name),
    };
}
