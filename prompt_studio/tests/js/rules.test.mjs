import assert from 'node:assert/strict';
import { test } from 'node:test';

import { compose } from '../../../static/js/prompt-studio/compose.js';
import { changeTarget, fieldValue, startImproving } from '../../../static/js/prompt-studio/model.js';
import { PROFILES } from '../../../static/js/prompt-studio/profiles.js';
import { applyFinding, check, LEVELS, LONG_MATERIAL } from '../../../static/js/prompt-studio/rules.js';
import { project } from './helpers.mjs';

const ids = (current) => check(current).map(({ id }) => id);
const find = (current, id) => check(current).find((finding) => finding.id === id);
const improve = (text, overrides) => startImproving(project({}, overrides), text);

test('an empty project asks for the task first', () => {
    PROFILES.forEach(({ key }) => {
        const [first] = check(project({}, { profile: key }));
        assert.equal(first.level, 'missing', key);
        assert.ok(ids(project({}, { profile: key })).includes('task:missing'));
    });
});

test('findings are complete, sorted and carry no score', () => {
    PROFILES.forEach(({ key }) => {
        const findings = check(project({ task: 'Do something good now' }, { profile: key }));
        const levels = findings.map(({ level }) => LEVELS.indexOf(level));
        assert.deepEqual(levels, [...levels].sort((a, b) => a - b));
        findings.forEach((finding) => {
            assert.ok(finding.title && finding.reason, finding.id);
            assert.ok(!('score' in finding) && !/%/.test(finding.title + finding.reason));
        });
        assert.equal(new Set(findings.map(({ id }) => id)).size, findings.length);
    });
});

test('each area of use has its own expectations', () => {
    assert.equal(find(project({ task: 'Change the export page' }, { profile: 'agent' }), 'need:acceptance').level, 'missing');
    assert.equal(find(project({ task: 'Change the export page' }), 'need:acceptance'), undefined);
    assert.equal(find(project({ task: 'Summarise the minutes' }, { profile: 'summary' }), 'need:material').level, 'missing');
    assert.equal(find(project({ task: 'A cup of tea' }, { profile: 'image' }), 'need:look').level, 'recommended');
    assert.ok(!ids(project({ task: 'A cup of tea' }, { profile: 'image' })).includes('need:answerFormat'));
});

test('a filled field settles the finding', () => {
    const before = project({ task: 'Extract the orders' }, { profile: 'data' });
    assert.ok(ids(before).includes('need:schema'));
    const after = applyFinding(before, find(before, 'need:schema'), 'number: string');
    assert.ok(!ids(after).includes('need:schema'));
    assert.match(compose(after).text, /number: string/);
});

test('in a pasted prompt topics are looked for in the text, umlauts included', () => {
    const vague = improve('Schreibe mir einen guten Text über Hunde.', { profile: 'writing' });
    assert.ok(['need:audience', 'need:tone', 'task:vague'].every((id) => ids(vague).includes(id)));
    const clear = improve('Schreibe für Anfänger einen sachlichen Text über Hunde, höchstens 200 Wörter.', { profile: 'writing' });
    assert.ok(!ids(clear).some((id) => ['need:audience', 'need:tone', 'need:length', 'task:vague'].includes(id)));
    assert.ok(!ids(improve('Erkläre Brüche. Danach Übungen.', { profile: 'learning' })).includes('need:exercises'));
});

test('vague words are whole words', () => {
    assert.match(find(project({ task: 'Make the text better and more interesting' }), 'task:vague').title, /better, interesting/);
    assert.equal(find(project({ task: 'Describe the Gutenberg press and goods traffic' }), 'task:vague'), undefined);
});

test('contradictions', () => {
    const contradictions = [
        [project({ task: 'Write a report', length: 'short', result: 'A detailed report' }), 'conflict:length'],
        [project({ task: 'Write a report', constraints: 'mindestens 500 Wörter\nhöchstens 300 Wörter' }), 'conflict:limit:Wörter'],
        [project({ task: 'Write a report', approach: 'Ask me questions first', constraints: 'No questions' }), 'conflict:ask'],
        [project({ task: 'Write a report', allowed: 'Push\nTest', forbidden: 'push' }), 'conflict:actions'],
        [project({ task: 'Write a report', answerFormat: 'JSON', result: 'Explain every value' }), 'conflict:data'],
    ];
    contradictions.forEach(([current, id]) => assert.equal(find(current, id)?.level, 'conflict', id));
    const fine = project({ task: 'Write a report', constraints: 'mindestens 300 Wörter\nhöchstens 500 Wörter', length: 'short' });
    assert.ok(!check(fine).some(({ level }) => level === 'conflict'));
});

test('access keys and personal data are noticed, also in variable values', () => {
    const variables = [{ name: 'k', value: `sk-${'a1'.repeat(15)}`, meaning: '', example: '', required: true }];
    assert.equal(find(project({ task: 'Use {{k}}' }, { variables }), 'secret').level, 'conflict');
    assert.ok(ids(project({ task: 'Connect', material: 'password = hunter2hunter2' })).includes('secret'));
    assert.ok(ids(project({ task: 'Answer jörg@example.org' })).includes('personal'));
    assert.ok(!ids(project({ task: 'Explain how a password manager works' })).includes('secret'));
});

test('a missing text is only reported when the prompt refers to one', () => {
    assert.ok(ids(project({ task: 'Fasse den folgenden Text zusammen' })).includes('material:referred'));
    assert.ok(!ids(project({ task: 'Fasse den folgenden Text zusammen', material: 'Text' })).includes('material:referred'));
    assert.ok(!ids(project({ task: 'Write a text about cats' })).includes('material:referred'));
});

test('internal thoughts are not requested', () => {
    const current = project({ task: 'Solve it and show me your chain of thought' }, { promptLanguage: 'en' });
    assert.match(find(current, 'reasoning').suggest, /short reason/);
});

test('undeclared variables can be declared in one step', () => {
    const current = project({ task: 'Write about {{topic}} for {{audience}}' });
    const after = applyFinding(current, find(current, 'variables:undeclared'));
    assert.deepEqual(after.variables.map(({ name }) => name), ['topic', 'audience']);
    assert.equal(find(after, 'variables:missing').level, 'missing');
});

test('the target changes hints, not the text', () => {
    const agent = changeTarget(project({ task: 'Change the page' }, { profile: 'agent' }), { mode: 'chat' });
    assert.equal(applyFinding(agent, find(agent, 'target:agent-mode')).target.mode, 'agent');
    const long = project({ task: 'Summarise', material: 'x'.repeat(LONG_MATERIAL + 1) }, { profile: 'summary' });
    assert.ok(!ids(long).includes('target:material-first'));
    const claude = changeTarget(long, { family: 'claude' });
    const finding = find(claude, 'target:material-first');
    assert.match(finding.source, /^https:\/\/platform\.claude\.com/);
    const moved = applyFinding(claude, finding);
    assert.deepEqual(moved.fields, long.fields);
    assert.ok(!ids(moved).includes('target:material-first'));
});

test('dismissed findings stay away, others remain', () => {
    const current = project({ task: 'Make it good please now' });
    const without = { ...current, dismissed: ['task:vague'] };
    assert.ok(!ids(without).includes('task:vague'));
    assert.equal(ids(without).length, ids(current).length - 1);
});

test('suggestions are added as edited, never on their own', () => {
    const current = project({ task: 'Research heat pumps', sources: '' }, { profile: 'research', promptLanguage: 'de' });
    const finding = find(current, 'need:sources');
    assert.match(finding.suggest, /Quelle/);
    assert.equal(fieldValue(current, 'sources'), '');
    assert.equal(fieldValue(applyFinding(current, finding, 'Nur Destatis'), 'sources'), 'Nur Destatis');
    assert.equal(applyFinding(current, finding, '  '), current);
});

test('a long prompt is checked quickly', () => {
    const text = 'kurz und ausführlich, mindestens 3 Wörter {{x}} folgende '.repeat(3_000);
    const start = performance.now();
    check(improve(text));
    assert.ok(performance.now() - start < 1_000);
});
