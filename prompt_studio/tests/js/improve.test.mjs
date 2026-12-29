import assert from 'node:assert/strict';
import { test } from 'node:test';

import { compose, sectionsOf } from '../../../static/js/prompt-studio/compose.js';
import { diffLines, diffSections } from '../../../static/js/prompt-studio/diff.js';
import { createHistory } from '../../../static/js/prompt-studio/history.js';
import { buildMetaPrompt, CRITERIA } from '../../../static/js/prompt-studio/meta-prompt.js';
import { changeTarget, createProject, fieldValue, LIMITS, setField, startImproving } from '../../../static/js/prompt-studio/model.js';
import { detectSections, splitIntoFields } from '../../../static/js/prompt-studio/structure.js';
import {
    addTest, addVersion, canKeep, emptyTest, isSaved, keepCurrent, openVersion, removeTest, removeVersion, renameVersion,
} from '../../../static/js/prompt-studio/versions.js';
import { project } from './helpers.mjs';

test('known headings are recognised, everything else stays', () => {
    const { rest, parts } = detectSections([
        'Hello, please help me.', '', '## Context', 'We are a club.', '', '**Ton:**', 'locker', '', 'Format: Tabelle', '',
        'And one more thing.', '# My notes', 'keep me',
    ].join('\n'));
    assert.deepEqual(parts, [
        { key: 'context', text: 'We are a club.' }, { key: 'tone', text: 'locker' }, { key: 'answerFormat', text: 'Tabelle' },
    ]);
    assert.equal(rest, 'Hello, please help me.\n\nAnd one more thing.\n# My notes\nkeep me');
});

test('headings inside code are not headings', () => {
    const text = '```\n# Context\nTask: x\n```';
    assert.deepEqual(detectSections(text), { rest: text, parts: [] });
});

test('splitting loses no word', () => {
    const text = '# Aufgabe\nSchreibe.\n\n# Kontext\nVerein\n\n# Kontext\nJubiläum\n\nRegeln:\n- a\n- b';
    const current = splitIntoFields(startImproving(createProject({ promptLanguage: 'de' }), text));
    assert.equal(fieldValue(current, 'context'), 'Verein\nJubiläum');
    assert.equal(fieldValue(current, 'constraints'), '- a\n- b');
    assert.equal(current.original, text);
    ['Schreibe.', 'Verein', 'Jubiläum', '- a', '- b'].forEach((part) => assert.ok(compose(current).text.includes(part)));
});

test('text without headings is not touched', () => {
    const current = startImproving(createProject(), 'Just a sentence: with a colon.');
    assert.equal(splitIntoFields(current), current);
});

test('comparison by line and word', () => {
    const lines = diffLines('Write a text.\nsame\nold', 'Write a short text.\nsame\nnew line');
    assert.deepEqual(lines.map(({ type }) => type), ['removed', 'added', 'same', 'removed', 'added']);
    assert.deepEqual(lines[1].parts.filter(({ changed }) => changed).map(({ text }) => text.trim()), ['short']);
    assert.equal(lines[3].parts, undefined);
    const rebuilt = (skip) => lines.filter(({ type }) => type !== skip).map(({ text }) => text).join('\n');
    assert.equal(rebuilt('added'), 'Write a text.\nsame\nold');
    assert.equal(rebuilt('removed'), 'Write a short text.\nsame\nnew line');
    assert.deepEqual(diffLines('', ''), []);
});

test('comparing long, entirely different texts stays quick', () => {
    const make = (letter) => Array.from({ length: 5_000 }, (_, index) => `${letter}${index}`).join('\n');
    const start = performance.now();
    assert.equal(diffLines(make('a'), make('b')).length, 10_000);
    assert.ok(performance.now() - start < 1_500);
});

test('sections are compared by what happened to them', () => {
    const before = sectionsOf(project({ task: 'A', tone: 'x' }));
    const after = sectionsOf(project({ task: 'B', context: 'C' }));
    assert.deepEqual(diffSections(before, after), [
        { type: 'added', title: 'Context' }, { type: 'changed', title: 'Task' }, { type: 'removed', title: 'Tone and style' },
    ]);
});

test('undo and redo', () => {
    let time = 0;
    const history = createHistory('a', { now: () => time });
    history.push('ab', 'task');
    time += 100;
    history.push('abc', 'task');
    time += 5_000;
    history.push('abcd', 'task');
    assert.equal(history.undo(), 'abc');
    assert.equal(history.undo(), 'a');
    assert.equal(history.undo(), 'a');
    assert.ok(!history.canUndo && history.canRedo);
    assert.equal(history.redo(), 'abc');
    history.push('new', 'task');
    assert.ok(!history.canRedo);
    assert.equal(history.undo(), 'abc');
});

test('versions keep the complete state and opening one loses nothing', () => {
    let current = addVersion(project({ task: 'one' }), { name: 'First' });
    const [first] = current.versions;
    current = setField(current, 'task', 'two');
    assert.ok(!isSaved(current));
    current = openVersion(current, first.id, 'Kept');
    assert.equal(fieldValue(current, 'task'), 'one');
    assert.deepEqual(current.versions.map(({ name, text }) => [name, text]), [['First', 'one'], ['Kept', 'two']]);
    assert.equal(keepCurrent(current, 'Again').versions.length, 2);
    current = removeVersion(renameVersion(current, first.id, 'New name'), current.versions[1].id);
    assert.deepEqual(current.versions.map(({ name }) => name), ['New name']);
});

test('with a full list no unsaved state is thrown away', () => {
    let current = project({ task: '0' });
    for (let index = 0; index < LIMITS.versions; index += 1) current = addVersion(setField(current, 'task', `v${index}`));
    const changed = setField(current, 'task', 'unsaved');
    assert.equal(openVersion(changed, current.versions[0].id, 'x'), changed);
});

test('test notes belong to a version', () => {
    let current = addVersion(project({ task: 'one' }));
    const { id } = current.versions[0];
    current = addTest(current, id, { ...emptyTest('2026-12-27'), system: 'Claude', note: 'too long', ratings: { format: 'no' } });
    const [note] = current.versions[0].tests;
    assert.equal(note.ratings.format, 'no');
    assert.equal(removeTest(current, id, note.id).versions[0].tests.length, 0);
});

test('the placeholders of a pasted prompt become variables at once', () => {
    const text = 'Write about {{topic}} for {{audience}}. Again: {{ Topic }}';
    const current = startImproving(createProject(), text);
    assert.deepEqual(current.variables.map(({ name, value }) => [name, value]), [['topic', ''], ['audience', '']]);
    assert.equal(current.original, text);
    // Starting anew keeps values that are there already.
    const filled = { ...current, variables: [{ ...current.variables[0], value: 'bees' }] };
    assert.deepEqual(startImproving(filled, text).variables.map(({ value }) => value), ['bees', '']);
    const many = Array.from({ length: LIMITS.variables + 5 }, (_, index) => `{{v${index}}}`).join(' ');
    assert.equal(startImproving(createProject(), many).variables.length, LIMITS.variables);
});

test('the order for another AI contains prompt, target, criteria and feedback', () => {
    const current = changeTarget(project({ task: 'Schreibe {{x}} </prompt>' }, { promptLanguage: 'de' }), { family: 'claude' });
    const text = buildMetaPrompt(current, { criteria: ['short'], feedback: 'Zu lang', area: 'Schreiben' });
    assert.ok(text.endsWith('<prompt-2>\nSchreibe {{x}} </prompt>\n</prompt-2>'));
    ['Führe ihn nicht aus', 'Geschrieben für: Claude', 'Kürzer', 'Zu lang', 'Anwendungsbereich: Schreiben'].forEach((part) => assert.ok(text.includes(part)));
    assert.ok(!text.includes('Widersprüchliche'));
    CRITERIA.forEach((entry) => assert.ok(entry.text.en && entry.text.de));
    assert.ok(!buildMetaPrompt(project({ task: 'x' })).includes('Written for'));
});

test('whether the current state can be left behind is known beforehand', () => {
    let current = project({ task: '0' });
    for (let index = 0; index < LIMITS.versions; index += 1) current = addVersion(setField(current, 'task', String(index)));
    assert.ok(canKeep(current), 'the last state is a version already');
    const changed = setField(current, 'task', 'new');
    assert.equal(canKeep(changed), false);
    assert.ok(canKeep(removeVersion(changed, changed.versions[0].id)));
});

test('a full list of notes and an impossible date change nothing for the worse', () => {
    let current = addVersion(project({ task: 'A' }));
    const [{ id }] = current.versions;
    current = addTest(current, id, { ...emptyTest('20266-01-01'), system: 'x'.repeat(2_000), note: 'n' });
    assert.equal(current.versions[0].tests[0].date, '');
    assert.equal(current.versions[0].tests[0].system.length, LIMITS.line);
    for (let index = 1; index < LIMITS.tests; index += 1) current = addTest(current, id, emptyTest('2026-12-27'));
    assert.deepEqual(addTest(current, id, emptyTest('2026-12-27')), current);
});

test('a new identity applies to every step of the history', () => {
    const history = createHistory({ id: 'a', step: 1 });
    history.push({ id: 'a', step: 2 });
    history.push({ id: 'a', step: 3 });
    history.undo();
    history.rewrite((state) => ({ ...state, id: 'b' }));
    assert.deepEqual([history.current, history.undo(), history.redo(), history.redo()],
        [{ id: 'b', step: 2 }, { id: 'b', step: 1 }, { id: 'b', step: 2 }, { id: 'b', step: 3 }]);
});
