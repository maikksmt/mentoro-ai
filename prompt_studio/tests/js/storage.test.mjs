import assert from 'node:assert/strict';
import { test } from 'node:test';

import { createProject } from '../../../static/js/prompt-studio/model.js';
import { createStorage, STORAGE_KEY } from '../../../static/js/prompt-studio/storage.js';
import { memoryStorage, project, rich, withoutIds } from './helpers.mjs';

const PASSWORD = 'vier Wörter für Zebras';
// The fewest rounds the storage accepts, so that the tests stay quick.
const tab = (backend, options = {}) => createStorage(() => backend, { iterations: 100_000, ...options });

async function opened(backend, options) {
    const storage = tab(backend, options);
    assert.deepEqual(await storage.unlock(PASSWORD), { ok: true });
    return storage;
}

const refusal = (reason) => ({ ok: false, reason });

test('nothing is stored before the first save', async () => {
    const backend = memoryStorage();
    const storage = tab(backend);
    assert.ok(storage.available());
    assert.deepEqual(await storage.refresh(), { state: 'empty', count: 0, projects: [] });
    assert.deepEqual(await storage.save(createProject()), refusal('locked'));
    await storage.unlock(PASSWORD);
    assert.equal(backend.data.size, 0);
});

test('what lies in the browser reveals nothing of a project', async () => {
    const backend = memoryStorage();
    const storage = await opened(backend);
    const secret = 'Zebrafink7431';
    assert.ok((await storage.save(project({ task: secret }, { name: secret }))).ok);
    const raw = backend.getItem(STORAGE_KEY);
    assert.ok(!raw.includes(secret) && !raw.includes(PASSWORD));
    const [entry] = JSON.parse(raw).projects;
    assert.deepEqual(Object.keys(entry).sort(), ['body', 'head', 'id', 'revision']);
    [entry.body.data, entry.head.data].forEach((data) => assert.ok(!Buffer.from(data, 'base64').includes(secret)));
});

test('only the right password opens it, in any spelling of its letters', async () => {
    const backend = memoryStorage();
    const before = rich();
    await (await opened(backend)).save(before);
    const other = tab(backend);
    assert.deepEqual(await other.refresh(), { state: 'locked', count: 1, projects: [] });
    assert.deepEqual(await other.load(before.id), refusal('locked'));
    assert.deepEqual(await other.unlock(`${PASSWORD}!`), refusal('password'));
    assert.equal(other.view.state, 'locked');
    assert.deepEqual(await other.unlock(PASSWORD.normalize('NFD')), { ok: true });
    assert.equal(other.view.projects[0].name, before.name);
    const { project: after } = await other.load(before.id);
    assert.deepEqual(withoutIds(after), withoutIds(before));
    assert.equal(after.id, before.id);
});

test('saving, deleting one and all', async () => {
    const backend = memoryStorage();
    const storage = await opened(backend);
    const [one, two] = [rich(), createProject({ name: 'Two' })];
    for (const entry of [one, two, one]) assert.ok((await storage.save(entry)).ok);
    assert.equal(storage.view.count, 2);
    assert.deepEqual(await storage.remove(one.id), { ok: true });
    assert.deepEqual(storage.view.projects.map(({ name }) => name), ['Two']);
    assert.deepEqual(await storage.clear(), { ok: true });
    assert.equal(backend.data.size, 0);
    assert.equal(storage.view.state, 'empty');
});

test('a deletion that did not happen is not reported as one', async () => {
    const backend = memoryStorage();
    const storage = await opened(backend);
    const current = createProject({ name: 'A' });
    await storage.save(current);
    await storage.save(createProject({ name: 'B' }));
    const { setItem, removeItem } = backend;
    // One that throws and one that silently does nothing.
    for (const broken of [() => { throw new Error('SecurityError'); }, () => {}]) {
        backend.setItem = broken;
        backend.removeItem = broken;
        assert.deepEqual(await storage.remove(current.id), refusal('unavailable'));
        assert.deepEqual(await storage.clear(), refusal('unavailable'));
        assert.equal((await storage.refresh()).count, 2);
    }
    Object.assign(backend, { setItem, removeItem });
    assert.ok((await storage.remove(current.id)).ok);
});

test('two tabs do not overwrite each other', async () => {
    const backend = memoryStorage();
    const [first, second] = [await opened(backend), tab(backend)];
    const current = createProject({ name: 'A' });
    await first.save(current);
    await second.unlock(PASSWORD);
    await second.load(current.id);
    assert.ok((await second.save({ ...current, name: 'B' })).ok);
    assert.deepEqual(await first.save({ ...current, name: 'C' }), refusal('conflict'));
    assert.equal((await first.refresh()).projects[0].name, 'B');
});

test('an old state does not delete a newer one', async () => {
    const backend = memoryStorage();
    const [first, second] = [await opened(backend), tab(backend)];
    const current = createProject({ name: 'A' });
    await first.save(current);
    await second.unlock(PASSWORD);
    await second.load(current.id);
    await second.save({ ...current, name: 'newer' });
    assert.deepEqual(await first.remove(current.id), refusal('conflict'));
    assert.deepEqual(first.view.projects.map(({ name }) => name), ['newer']);
    assert.ok((await first.remove(current.id, first.view.projects[0].revision)).ok);
    assert.equal(backend.data.size, 0);
});

test('what was deleted does not come back by itself', async () => {
    const backend = memoryStorage();
    const [first, second] = [await opened(backend), tab(backend)];
    const current = createProject({ name: 'A' });
    await first.save(current);
    await second.unlock(PASSWORD);
    await second.load(current.id);
    await second.remove(current.id);
    assert.deepEqual(await first.save({ ...current, name: 'late' }), refusal('deleted'));
    // Neither from a save of the same tab that was still waiting.
    const [, late] = await Promise.all([second.clear(), second.save(current)]);
    assert.equal(late.ok, false);
    assert.equal(backend.data.size, 0);
    // Asked for, it does.
    assert.ok((await first.save(current, { again: true })).ok);
    const [saved, removed] = await Promise.all([first.save({ ...current, name: 'x' }), first.remove(current.id)]);
    assert.ok(saved.ok && removed.ok);
    assert.equal(backend.data.size, 0);
});

test('a new password in another tab locks this one', async () => {
    const backend = memoryStorage();
    const first = await opened(backend);
    const current = createProject({ name: 'A' });
    await first.save(current);
    const second = await opened(backend);
    await second.clear();
    await second.unlock('a completely different one');
    await second.save(createProject({ name: 'New' }));
    assert.deepEqual(await first.save(current), refusal('deleted'));
    assert.equal(first.view.state, 'locked');
    assert.deepEqual(await first.save(createProject()), refusal('locked'));
    assert.equal((await second.refresh()).count, 1);
});

test('blocked and full storage', async () => {
    const denied = createStorage(() => { throw new Error('SecurityError'); });
    assert.equal(denied.available(), false);
    assert.equal((await denied.refresh()).state, 'unavailable');
    assert.deepEqual(await denied.unlock(PASSWORD), refusal('unavailable'));
    assert.deepEqual(await denied.remove('x'), refusal('unavailable'));
    assert.deepEqual(await denied.clear(), refusal('unavailable'));
    const backend = memoryStorage();
    const storage = await opened(backend);
    const current = createProject();
    await storage.save(current);
    backend.setItem = () => { throw Object.assign(new Error(), { name: 'QuotaExceededError' }); };
    assert.deepEqual(await storage.save({ ...current, name: 'x' }), refusal('full'));
    backend.getItem = () => { throw new Error('SecurityError'); };
    assert.deepEqual(await storage.load(current.id), refusal('unavailable'));
    // Without encryption nothing is stored at all.
    assert.equal(tab(memoryStorage(), { subtle: null }).available(), false);
});

test('data that is damaged, older or not ours is neither used nor overwritten', async () => {
    const plain = JSON.stringify({ version: 1, projects: [{ id: 'x', revision: '1', file: {} }] });
    for (const raw of ['{', '5', 'null', '{"projects":[1]}', plain]) {
        const backend = memoryStorage();
        backend.setItem(STORAGE_KEY, raw);
        const storage = tab(backend);
        assert.equal((await storage.refresh()).state, 'damaged');
        assert.deepEqual(await storage.unlock(PASSWORD), refusal('damaged'));
        assert.deepEqual(await storage.remove('x'), refusal('damaged'));
        assert.equal(backend.getItem(STORAGE_KEY), raw);
        assert.ok((await storage.clear()).ok);
    }
});

test('a changed or exchanged entry is recognised, the others stay usable', async () => {
    const backend = memoryStorage();
    const storage = await opened(backend);
    const [one, two] = [createProject({ name: 'One' }), createProject({ name: 'Two' })];
    await storage.save(one);
    await storage.save(two);
    const vault = JSON.parse(backend.getItem(STORAGE_KEY));
    Object.assign(vault.projects[0], { head: vault.projects[1].head, body: vault.projects[1].body });
    backend.setItem(STORAGE_KEY, JSON.stringify(vault));
    const other = await opened(backend);
    assert.deepEqual(other.view.projects.map(({ name, damaged }) => [name, Boolean(damaged)]).sort(), [['', true], ['Two', false]]);
    assert.deepEqual(await other.load(one.id), refusal('damaged'));
    assert.ok((await other.load(two.id)).ok);
    assert.ok((await other.remove(one.id)).ok);
});
