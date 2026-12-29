import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { compose } from '../../../static/js/prompt-studio/compose.js';
import { addSection, createProject, LIMITS, setField, toggleSection } from '../../../static/js/prompt-studio/model.js';
import { exportProject, fileName, FORMAT, ImportError, importProject, toFile } from '../../../static/js/prompt-studio/transfer.js';
import { addTest, addVersion, emptyTest } from '../../../static/js/prompt-studio/versions.js';
import { project, rich, TEXT, withoutIds } from './helpers.mjs';

const refused = (data, code) => assert.throws(
    () => importProject(typeof data === 'string' ? data : JSON.stringify(data)),
    (error) => error instanceof ImportError && error.code === code,
);
const file = (more) => ({ format: FORMAT, version: 1, project: more });

test('export and import give back exactly the same project', () => {
    const before = rich();
    const after = importProject(exportProject(before));
    assert.deepEqual(withoutIds(after), withoutIds(before));
    assert.equal(compose(after, { filled: true }).text, compose(before, { filled: true }).text);
    assert.notEqual(after.id, before.id);
});

test('files that are no project are refused with a reason', () => {
    refused('{', 'not-json');
    refused('[]', 'other-format');
    refused({ hello: 1 }, 'other-format');
    refused({ ...file({}), version: 2 }, 'newer-version');
    refused({ ...file({}), version: '1' }, 'invalid');
    refused(`"${'x'.repeat(LIMITS.file)}"`, 'too-large');
});

test('wrong types and sizes are refused', () => {
    [
        null, [], { fields: [] }, { fields: { task: 1 } }, { mode: 'admin' },
        { name: {} }, { free: 5 }, { examples: {} }, { examples: ['x'] }, { examples: Array(LIMITS.examples + 1).fill({}) },
        { variables: [{ name: 'a b' }] }, { variables: [{ name: 'a', required: 'yes' }] }, { sections: [null] },
        { versions: [{ created: 'yesterday' }] }, { versions: [{ state: { fields: 'x' } }] },
        { versions: [{ tests: [{ ratings: { facts: 'perfect' } }] }] },
    ].forEach((data) => refused(file(data), 'invalid'));
});

test('unknown properties are ignored and prototypes stay clean', () => {
    const current = importProject('{"format":"mentoroai-prompt-project","version":1,"project":{"__proto__":{"x":1},"constructor":1,'
        + '"fields":{"__proto__":{"y":1},"task":"T","unknown":"U"},"profile":"__proto__","target":{"family":"toString"},"order":["task","evil"]}}');
    assert.deepEqual(current.fields, { task: 'T' });
    assert.equal(current.profile, 'general');
    assert.equal(current.target.family, '');
    assert.deepEqual(current.order, ['task']);
    assert.equal({}.x, undefined);
    assert.equal({}.y, undefined);
});

test('the agent of an older project becomes its tool', () => {
    const read = (target) => importProject(JSON.stringify(file({ target }))).target;
    const agent = { mode: 'agent', product: 'Claude', family: 'gpt', model: '', environment: 'claude-code', environmentName: '' };
    assert.deepEqual(read(agent), { ...agent, product: 'Claude Code', environment: '' });
    assert.equal(read({ ...agent, environment: 'other', environmentName: 'Robo' }).product, 'Robo (Claude)');
    assert.equal(read({ ...agent, product: '', environment: 'other', environmentName: 'Robo' }).product, 'Robo');
    assert.equal(read({ ...agent, environment: '' }).product, 'Claude');
    assert.equal(read({ ...agent, mode: 'chat' }).product, 'Claude');
});

test('markup and code stay plain text', () => {
    const attack = '<img src=x onerror=alert(1)>${alert(1)}{{constructor.constructor("alert(1)")()}}';
    const current = importProject(JSON.stringify(file({ name: attack, fields: { task: attack } })));
    assert.equal(compose(current, { filled: true }).text, attack);
});

test('file names work everywhere', () => {
    assert.equal(fileName({ name: 'Größe & Co. / 1' }, 'json'), 'grosse-co-1.json');
    assert.equal(fileName({ name: '../../' }, 'md'), 'prompt.md');
});

test('the published schema describes what is written', () => {
    const schema = JSON.parse(readFileSync(new URL('../../../docs/prompt-project.schema.json', import.meta.url), 'utf8'));
    const resolve = (node) => (node.$ref ? node.$ref.split('/').slice(1).reduce((found, key) => found[key], schema) : node);
    const visit = (value, node, path) => {
        const rule = resolve(node);
        if (Array.isArray(value)) value.forEach((entry, index) => visit(entry, rule.items, `${path}[${index}]`));
        else if (value !== null && typeof value === 'object') {
            Object.entries(value).forEach(([key, entry]) => {
                const next = rule.properties?.[key] ?? rule.additionalProperties;
                assert.ok(next, `${path}.${key} is not described`);
                visit(entry, next, `${path}.${key}`);
            });
            (rule.required || []).forEach((key) => assert.ok(key in value, `${path}.${key} is missing`));
        } else if (rule.enum) assert.ok(rule.enum.includes(value), `${path}: ${value}`);
        else assert.ok([rule.type].flat().includes(value === null ? 'null' : Number.isInteger(value) ? 'integer' : typeof value), path);
        if (typeof value === 'string' && rule.maxLength) assert.ok(rule.maxLength >= value.length);
    };
    visit(toFile(rich()), schema, 'file');
    assert.equal(schema.$defs.text.maxLength, LIMITS.file);
    assert.equal(schema.$defs.line.maxLength, LIMITS.line);
});

const same = (current) => assert.deepEqual(withoutIds(importProject(exportProject(current))), withoutIds(current));

test('a project with every list full can be opened again', () => {
    const fill = (count, make) => Array.from({ length: count }, (_, index) => make(index));
    let current = createProject({
        ...rich(), versions: [], order: [], off: [],
        examples: fill(LIMITS.examples, (index) => ({ input: `I${index}`, output: TEXT })),
        variables: fill(LIMITS.variables, (index) => ({ name: `v${index}`, meaning: '', example: '', value: TEXT, required: true })),
        sections: fill(LIMITS.sections, (index) => ({ id: crypto.randomUUID(), title: 'T'.repeat(LIMITS.line), text: `S${index}` })),
    });
    fill(LIMITS.versions, (index) => { current = addVersion(setField(current, 'task', `Task ${index}`), { name: `V${index}` }); });
    const [{ id }] = current.versions;
    fill(LIMITS.tests, () => { current = addTest(current, id, { ...emptyTest('2026-12-27'), note: TEXT }); });
    assert.equal(current.versions.length, LIMITS.versions);
    assert.equal(current.versions[0].tests.length, LIMITS.tests);
    same(current);
});

test('texts that grew beyond what can be typed are still accepted', () => {
    const long = 'ä'.repeat(LIMITS.text);
    same(project({ task: `${long}\n${long}` }, { free: long + long, original: long + long, mode: 'improve' }));
});

test('what an endless session leaves behind does not spoil the file', () => {
    let current = project({ task: 'T' }, { dismissed: Array.from({ length: 300 }, (_, index) => `hint:${index}`) });
    for (let index = 0; index < 300; index += 1) {
        current = addSection(current, { title: 'S', text: 'x' });
        current = toggleSection(current, `section:${current.sections[0].id}`);
        current = { ...current, sections: [] };
    }
    const after = importProject(exportProject(current));
    assert.deepEqual(after.off, []);
    assert.equal(after.dismissed.at(-1), 'hint:299');
});

test('a file too large to be opened again is not written', () => {
    let current = project({ material: 'x'.repeat(LIMITS.file / 10) });
    for (let index = 0; index < 11; index += 1) current = addVersion(setField(current, 'task', String(index)));
    assert.throws(() => exportProject(current), (error) => error instanceof ImportError && error.code === 'too-large');
});
