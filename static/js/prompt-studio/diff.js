// Comparing two texts: by line, and inside changed lines by word.

const MAX_CELLS = 4_000_000;

/** Longest common subsequence as a list of `{ type: same|removed|added, value }`. */
function sequence(before, after) {
    let start = 0;
    while (start < before.length && start < after.length && before[start] === after[start]) start += 1;
    let endBefore = before.length;
    let endAfter = after.length;
    while (endBefore > start && endAfter > start && before[endBefore - 1] === after[endAfter - 1]) {
        endBefore -= 1;
        endAfter -= 1;
    }
    const same = (value) => ({ type: 'same', value });
    const head = before.slice(0, start).map(same);
    const tail = before.slice(endBefore).map(same);
    const one = before.slice(start, endBefore);
    const two = after.slice(start, endAfter);
    const removed = (value) => ({ type: 'removed', value });
    const added = (value) => ({ type: 'added', value });
    // Two long texts with nothing in common would freeze the page.
    if (one.length * two.length > MAX_CELLS) return [...head, ...one.map(removed), ...two.map(added), ...tail];

    const width = two.length + 1;
    const table = new Uint32Array((one.length + 1) * width);
    for (let row = one.length - 1; row >= 0; row -= 1) {
        for (let column = two.length - 1; column >= 0; column -= 1) {
            table[row * width + column] = one[row] === two[column]
                ? table[(row + 1) * width + column + 1] + 1
                : Math.max(table[(row + 1) * width + column], table[row * width + column + 1]);
        }
    }
    const middle = [];
    let row = 0;
    let column = 0;
    while (row < one.length && column < two.length) {
        if (one[row] === two[column]) {
            middle.push(same(one[row]));
            row += 1;
            column += 1;
        } else if (table[(row + 1) * width + column] >= table[row * width + column + 1]) {
            middle.push(removed(one[row]));
            row += 1;
        } else {
            middle.push(added(two[column]));
            column += 1;
        }
    }
    return [...head, ...middle, ...one.slice(row).map(removed), ...two.slice(column).map(added), ...tail];
}

const words = (line) => line.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) || [];

function wordParts(before, after) {
    const steps = sequence(words(before), words(after));
    const kept = steps.filter(({ type, value }) => type === 'same' && value.trim()).length;
    // Lines without anything in common read better as a whole.
    if (kept * 3 < Math.min(words(before).length, words(after).length)) return null;
    const side = (skip) => steps.filter(({ type }) => type !== skip).reduce((parts, { type, value }) => {
        const changed = type !== 'same';
        if (parts.at(-1)?.changed === changed) parts.at(-1).text += value;
        else parts.push({ text: value, changed });
        return parts;
    }, []);
    return { removed: side('added'), added: side('removed') };
}

/** Lines of both texts: `{ type, text, parts? }`; `parts` marks the changed words. */
export function diffLines(before, after) {
    const lines = sequence(before === '' ? [] : before.split('\n'), after === '' ? [] : after.split('\n'))
        .map(({ type, value }) => ({ type, text: value }));
    let index = 0;
    while (index < lines.length) {
        if (lines[index].type === 'same') {
            index += 1;
            continue;
        }
        let end = index;
        while (end < lines.length && lines[end].type !== 'same') end += 1;
        const block = lines.slice(index, end);
        const removed = block.filter(({ type }) => type === 'removed');
        const added = block.filter(({ type }) => type === 'added');
        removed.slice(0, added.length).forEach((line, position) => {
            const parts = wordParts(line.text, added[position].text);
            if (parts) {
                line.parts = parts.removed;
                added[position].parts = parts.added;
            }
        });
        lines.splice(index, block.length, ...removed, ...added);
        index = end;
    }
    return lines;
}

/** Which sections were added, changed or removed between two composed prompts. */
export function diffSections(before, after) {
    const old = new Map(before.map((section) => [section.key, section]));
    const current = new Map(after.map((section) => [section.key, section]));
    return [
        ...after.filter(({ key }) => !old.has(key)).map(({ title }) => ({ type: 'added', title })),
        ...after.filter(({ key, text }) => old.has(key) && old.get(key).text !== text).map(({ title }) => ({ type: 'changed', title })),
        ...before.filter(({ key }) => !current.has(key)).map(({ title }) => ({ type: 'removed', title })),
    ];
}
