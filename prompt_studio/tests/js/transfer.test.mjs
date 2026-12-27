import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { compose } from '../../../static/js/prompt-studio/compose.js';
import { addSection, createProject, LIMITS, moveToFront, toggleSection } from '../../../static/js/prompt-studio/model.js';
import { createStorage, STORAGE_KEY } from '../../../static/js/prompt-studio/storage.js';
import { exportProject, fileName, FORMAT, fromFile, ImportError, importProject, toFile } from '../../../static/js/prompt-studio/transfer.js';
import { addTest, addVersion } from '../../../static/js/prompt-studio/versions.js';
import { memoryStorage, project } from './helpers.mjs';

const TEXT = 'Ä 🎉 „x“ \u202f\n\n\tTab\n    four  \n{{a}} <script>alert(1)</script> \\ "';

function rich() {
    let current = project({ task: TEXT, material: TEXT, base: TEXT }, {
        name: 'Größe & Co. / 1', mode: 'improve', level: 'advanced', profile: 'code', promptLanguage: 'de', style: 'compact', output: 'plain',
        original: TEXT, free: null, dismissed: ['task:vague'],
        examples: [{ input: TEXT, output: '' }],
        variables: [{ name: 'a', meaning: 'm', example: 'e', value: TEXT, required: false }],
        target: { mode: 'api', product: 'X', family: 'claude', model: 'M', environment: '', environmentName: '' },
    });
    current = addSection(current, { title: 'Own', text: TEXT });
    current = toggleSection(moveToFront(current, `section:${current.sections[0].id}`), 'material');
    current = addVersion(current, { name: 'V1', note: TEXT });
    return addTest(current, current.versions[0].id, {
        system: 'S', date: '2026-12-27', response: TEXT, note: TEXT, ratings: { facts: 'partly' },
    });
}

const withoutIds = (value) => JSON.parse(JSON.stringify(value, (key, entry) => (key === 'id' ? undefined : entry))
    .replace(/section:[0-9a-f-]{36}/g, 'section'));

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
        null, [], { fields: [] }, { fields: { task: 1 } }, { fields: { task: 'x'.repeat(LIMITS.text + 1) } }, { mode: 'admin' },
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
    assert.equal(schema.$defs.text.maxLength, LIMITS.text);
    assert.equal(schema.$defs.line.maxLength, LIMITS.line);
});

test('nothing is stored before the first save', () => {
    const backend = memoryStorage();
    const storage = createStorage(() => backend);
    assert.ok(storage.available());
    assert.deepEqual(storage.list(), []);
    assert.equal(backend.data.size, 0);
});

test('saving, loading, deleting one and all', () => {
    const backend = memoryStorage();
    const storage = createStorage(() => backend);
    const one = rich();
    const two = createProject({ name: 'Two' });
    assert.ok(storage.save(one).ok && storage.save(two).ok && storage.save(one).ok);
    assert.equal(storage.list().length, 2);
    assert.deepEqual(withoutIds(storage.load(one.id)), withoutIds(one));
    assert.equal(storage.load(one.id).id, one.id);
    storage.remove(one.id);
    assert.deepEqual(storage.list().map(({ name }) => name), ['Two']);
    storage.save(two);
    storage.clear();
    assert.equal(backend.data.size, 0);
    storage.save(createProject());
    storage.remove(storage.list()[0].id);
    assert.equal(backend.data.size, 0);
});

test('two tabs do not overwrite each other', () => {
    const backend = memoryStorage();
    const [first, second] = [createStorage(() => backend), createStorage(() => backend)];
    const current = createProject({ name: 'A' });
    first.save(current);
    second.load(current.id);
    assert.ok(second.save({ ...current, name: 'B' }).ok);
    assert.deepEqual(first.save({ ...current, name: 'C' }), { ok: false, reason: 'conflict' });
    assert.equal(first.list()[0].name, 'B');
    second.clear();
    assert.deepEqual(first.save(current), { ok: false, reason: 'deleted' });
    assert.equal(backend.data.size, 0);
});

test('blocked, full and damaged storage', () => {
    const blocked = createStorage(() => { throw new Error('SecurityError'); });
    assert.equal(blocked.available(), false);
    assert.deepEqual(blocked.list(), []);
    assert.deepEqual(blocked.save(createProject()), { ok: false, reason: 'unavailable' });
    assert.equal(blocked.clear(), false);
    const full = Object.assign(memoryStorage(), { setItem() { throw Object.assign(new Error(), { name: 'QuotaExceededError' }); } });
    assert.deepEqual(createStorage(() => full).save(createProject()), { ok: false, reason: 'full' });
    ['{', '5', '{"projects":[1,null,{"id":"x"}]}'].forEach((raw) => {
        const backend = memoryStorage();
        backend.setItem(STORAGE_KEY, raw);
        assert.ok(Array.isArray(createStorage(() => backend).list()));
        assert.ok(createStorage(() => backend).save(createProject()).ok);
    });
});

test('stored data is checked like an imported file', () => {
    const backend = memoryStorage();
    backend.setItem(STORAGE_KEY, JSON.stringify({ projects: [{ id: 'x', revision: '1', file: file({ fields: { task: 5 } }) }] }));
    assert.throws(() => createStorage(() => backend).load('x'), ImportError);
    assert.throws(() => fromFile({ format: 'x' }), ImportError);
});
