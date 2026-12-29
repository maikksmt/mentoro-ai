import assert from 'node:assert/strict';
import { test } from 'node:test';

import { createAccountStorage } from '../../../static/js/prompt-studio/account.js';
import { createProject } from '../../../static/js/prompt-studio/model.js';
import { project, rich, withoutIds } from './helpers.mjs';

const PASSWORD = 'vier Wörter für Zebras';
const SECRET = 'Zebrafink7431';
const refusal = (reason) => ({ ok: false, reason });

/** The rules of prompt_studio/account.py, in memory. */
function server() {
    const state = { lock: null, projects: new Map(), sent: [], broken: null };
    const answer = (status, body) => ({ ok: status < 400, status, json: async () => { if (body === undefined) throw new SyntaxError('no JSON'); return structuredClone(body); } });
    const refuse = (status, reason) => answer(status, { reason });
    state.request = async (url, { method, headers, body }) => {
        if (state.broken) return state.broken({ url, method });
        assert.equal(headers['X-CSRFToken'], 'token');
        assert.ok(url.startsWith('/account/'));
        const path = url.slice('/account/'.length);
        const data = body && JSON.parse(body);
        state.sent.push(`${method} ${path} ${body ?? ''}`);
        if (path === 'lock/') {
            if (method === 'PUT') {
                if (state.lock) return refuse(409, 'locked');
                state.lock = data;
            } else {
                if ([...state.projects.values()].some(({ content }) => content.sealed)) return refuse(409, 'sealed');
                state.lock = null;
            }
            return answer(204);
        }
        if (!path) {
            if (method === 'DELETE') {
                state.projects.clear();
                state.lock = null;
                return answer(204);
            }
            return answer(200, { lock: state.lock, projects: [...state.projects].map(([id, { revision, content }]) => ({
                id, revision, updated: '2026-12-29T00:00:00Z',
                ...(content.sealed ? { sealed: content.summary } : { name: content.project.name, mode: content.project.mode }),
            })) });
        }
        const id = path.slice(0, -1);
        const known = state.projects.get(id);
        if (method === 'DELETE') {
            state.projects.delete(id);
            return answer(204);
        }
        if (method === 'GET') return known ? answer(200, known) : refuse(404, 'deleted');
        const { previous, again, unprotected, content } = data;
        const lock = content.lock ?? null;
        if (lock !== (state.lock?.id ?? null) && !(lock === null && unprotected)) return refuse(409, 'locked');
        if (!known && previous && !again) return refuse(409, 'deleted');
        if (known && known.revision !== previous) return refuse(409, 'conflict');
        const revision = crypto.randomUUID();
        state.projects.set(id, { revision, content });
        return answer(200, { revision });
    };
    return state;
}

const page = (state) => createAccountStorage({ url: '/account/', token: 'token' }, { request: state.request, iterations: 100_000 });
async function opened(state) {
    const storage = page(state);
    await storage.refresh();
    return storage;
}

test('signing in is enough: stored, listed and opened again', async () => {
    const state = server();
    const storage = await opened(state);
    assert.deepEqual(storage.view, { state: 'open', count: 0, projects: [], locked: false, unprotected: 0 });
    const before = rich();
    assert.deepEqual(await storage.save(before), { ok: true });
    const other = await opened(state);
    assert.equal(other.view.projects[0].name, before.name);
    const { project: after } = await other.load(before.id);
    assert.deepEqual(withoutIds(after), withoutIds(before));
    assert.equal(after.id, before.id);
});

test('two devices do not overwrite each other, and what was deleted stays deleted', async () => {
    const state = server();
    const [first, second] = [await opened(state), await opened(state)];
    const current = createProject({ name: 'A' });
    await first.save(current);
    await second.load(current.id);
    assert.ok((await second.save({ ...current, name: 'B' })).ok);
    assert.deepEqual(await first.save({ ...current, name: 'C' }), refusal('conflict'));
    await second.remove(current.id);
    assert.deepEqual(await first.save(current), refusal('deleted'));
    assert.ok((await first.save(current, { again: true })).ok);
});

test('with an extra password the server gets nothing readable', async () => {
    const state = server();
    const storage = await opened(state);
    const one = project({ task: SECRET }, { name: SECRET });
    await storage.save(one);
    assert.deepEqual(await storage.protect(PASSWORD), { ok: true });
    await storage.save(createProject({ name: `${SECRET} two` }));
    const now = JSON.stringify([state.lock, ...state.projects.values()]);
    assert.ok(!now.includes(SECRET) && !now.includes(PASSWORD));
    assert.ok(!state.sent.some((entry) => entry.includes(PASSWORD)));
    assert.deepEqual([storage.view.locked, storage.view.unprotected, storage.view.count], [true, 0, 2]);

    const other = await opened(state);
    assert.deepEqual([other.view.state, other.view.count, other.view.projects], ['locked', 2, []]);
    assert.deepEqual(await other.save(createProject({ name: 'x' })), refusal('locked'));
    assert.deepEqual(await other.load(one.id), refusal('locked'));
    assert.deepEqual(await other.unlock(`${PASSWORD}!`), refusal('password'));
    assert.deepEqual(await other.unlock(PASSWORD), { ok: true });
    assert.deepEqual(other.view.projects.map(({ name }) => name).sort(), [SECRET, `${SECRET} two`]);
    assert.equal((await other.load(one.id)).project.fields.task, SECRET);

    assert.deepEqual(await other.unprotect(), { ok: true });
    assert.equal(state.lock, null);
    assert.equal(other.view.locked, false);
    assert.ok([...state.projects.values()].every(({ content }) => content.project));
});

test('a page from before the password does not store readable text beside it', async () => {
    const state = server();
    const [old, current] = [await opened(state), await opened(state)];
    await current.protect(PASSWORD);
    assert.deepEqual(await old.save(createProject({ name: SECRET })), refusal('locked'));
    assert.equal(state.projects.size, 0);
});

test('an interrupted change is continued, and an older open state still meets its conflict', async () => {
    const state = server();
    const [first, second] = [await opened(state), await opened(state)];
    const [one, two] = [createProject({ name: 'one' }), createProject({ name: 'two' })];
    await first.save(one);
    await first.save(two);
    await second.load(one.id);
    await second.save({ ...one, name: 'one, newer' });
    // The connection breaks after the first project.
    const { request } = state;
    let writes = 0;
    state.request = async (url, options) => {
        if (options.method === 'PUT' && (writes += 1) > 2) throw new TypeError('network');
        return request(url, options);
    };
    const flaky = createAccountStorage({ url: '/account/', token: 'token' }, { request: (...args) => state.request(...args), iterations: 100_000 });
    await flaky.load(one.id);
    assert.deepEqual(await flaky.protect(PASSWORD), refusal('offline'));
    assert.deepEqual([flaky.view.locked, flaky.view.unprotected], [true, 1]);
    state.request = request;
    assert.deepEqual(await flaky.protectRest(), { ok: true });
    assert.equal(flaky.view.unprotected, 0);
    await first.unlock(PASSWORD);
    await first.load(two.id);
    await first.unprotect();
    assert.deepEqual(await first.save({ ...one, name: 'old state' }), refusal('conflict'));
    assert.ok((await first.save({ ...two, name: 'two, newer' })).ok);
});

test('every failure has a name, and nothing throws', async () => {
    const state = server();
    const storage = await opened(state);
    const current = createProject({ name: 'A' });
    await storage.save(current);
    const cases = [
        [() => { throw new TypeError('network'); }, 'offline'], [() => ({ ok: false, status: 502, json: async () => { throw new SyntaxError(); } }), 'offline'],
        [() => ({ ok: false, status: 403, json: async () => { throw new SyntaxError(); } }), 'signedout'],
        [() => ({ ok: false, status: 413, json: async () => { throw new SyntaxError(); } }), 'toolarge'],
        [() => ({ ok: true, status: 200, json: async () => { throw new SyntaxError(); } }), 'offline'],
    ];
    for (const [broken, reason] of cases) {
        state.broken = broken;
        for (const work of [() => storage.save(current), () => storage.remove(current.id), () => storage.clear(), () => storage.load(current.id)]) {
            assert.deepEqual(await work(), refusal(reason));
        }
    }
    state.broken = () => { throw new TypeError('network'); };
    await storage.refresh();
    assert.deepEqual([storage.view.state, storage.view.count], ['offline', 1]);
    state.broken = null;
    assert.equal((await storage.refresh()).state, 'open');
    state.projects.get(current.id).content = { format: 'x' };
    assert.deepEqual(await storage.load(current.id), refusal('damaged'));
});

test('a weak or broken lock is refused', async () => {
    const state = server();
    await (await opened(state)).protect(PASSWORD);
    state.lock.iterations = 1;
    assert.deepEqual(await (await opened(state)).unlock(PASSWORD), refusal('damaged'));
});
