/*
 * Helper for the MentoroAI Studio. Runs in a browser tab that is signed in to the
 * Studio. Guides, templates and examples go through its import, which stores both languages
 * together or not at all; terms and tools through its forms. Permissions, conflict checks and
 * version history are those of the Studio. It can look things up, save drafts and submit them.
 *
 * It has deliberately no function that approves, publishes, plans, archives, deletes or
 * changes roles. Those decisions belong to a person.
 *
 * Usage: see SKILL.md. Every function returns plain data; nothing is thrown away silently.
 */
var MentoroStudio = (() => {
    const TYPES = {guide: 'guides', example: 'usecases', prompt: 'prompts', term: 'glossary', tool: 'tools'};
    const PUBLIC = {guide: 'guides', example: 'usecases', prompt: 'prompts'};
    const STATUS = {
        Entwurf: 'draft', Draft: 'draft', 'In Prüfung': 'review', 'In review': 'review', 'Überarbeitung nötig': 'rework',
        'Needs rework': 'rework', Freigegeben: 'approved', Approved: 'approved', 'Veröffentlicht': 'published',
        Published: 'published', Archiviert: 'archived', Archived: 'archived',
    };
    const LANGUAGES = ['de', 'en'];
    const ACCOUNT = 'Mentoro AI';
    let parts = {};

    class Stop extends Error {
        constructor(reason, details = {}) { super(reason); this.details = details; }
    }
    // Every public function answers with {ok: …}, so that no failure looks like a success.
    const answer = work => async (...values) => {
        try {
            return {ok: true, ...await work(...values)};
        } catch (error) {
            return {ok: false, reason: error.message, ...error.details};
        }
    };
    const clean = text => (text || '').replace(/\s+/g, ' ').trim();
    const same = (a, b) => clean(a).toLowerCase() === clean(b).toLowerCase();

    // --- pages ----------------------------------------------------------------

    async function request(path, options, answers = false) {
        let response;
        try {
            response = await fetch(path, {credentials: 'same-origin', ...options});
        } catch (error) {
            const writing = options && options.method === 'POST';
            throw new Stop(writing
                ? 'The connection failed while saving. Whether it was saved is unknown: look with find() before trying again.'
                : `The connection failed: ${error.message}`, {unknown_result: Boolean(writing)});
        }
        const body = await response.text();
        if (response.url.includes('/accounts/login/')) throw new Stop('Not signed in to the Studio. A person has to sign in.');
        // A refusal of the import explains itself, whatever its status.
        if (answers && (response.headers.get('Content-Type') || '').startsWith('application/json')) return {response, body};
        if (response.status === 403) throw new Stop('This account may not do that (403).', {status_code: 403});
        if (response.status === 404) throw new Stop('Not found, or it belongs to somebody else (404).', {status_code: 404});
        if (response.status >= 500) throw new Stop(`The Studio reported an error (${response.status}).`, {status_code: response.status});
        return {response, body};
    }

    async function page(path, options) {
        const {response, body} = await request(path, options);
        return {response, document: new DOMParser().parseFromString(body, 'text/html')};
    }

    // --- the import and export of the Studio (docs/STUDIO.md, studio/entry.schema.json) ------

    const HEAD = {format: 'mentoroai-studio-entry', version: 1};
    const objectPath = (type, id) => `/de/studio/content/${TYPES[type]}/${id}/`;

    /** The stored entry with its token, and what the format leaves out: status, author, date. */
    async function exported(type, id) {
        const {body} = await request(`${objectPath(type, id)}export/?details`);
        return JSON.parse(body);
    }

    /** Store or submit one entry. The answer of the server, or a Stop with its reasons. */
    async function transfer(entry, action) {
        const path = '/de/studio/content/import/';
        const token = (await page(path)).document.querySelector('input[name=csrfmiddlewaretoken]').value;
        const {response, body} = await request(`${path}?do=${action}`, {
            method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': token},
            body: JSON.stringify({...HEAD, account: ACCOUNT, ...entry}),
        }, true);
        let result;
        try { result = JSON.parse(body); } catch (error) { throw new Stop('The answer of the Studio is not readable. Look with find() before trying again.', {status_code: response.status, unknown_result: true}); }
        if (result.ok) return result;
        const {ok, reason, code, problems: list, ...facts} = result;
        const known = {
            account: `Signed in as "${facts.account}", not as "${ACCOUNT}". Nothing was saved. A person has to change the account.`,
            duplicate: 'There is already an entry with this title or address. Nothing was saved.',
            conflict: 'Somebody else changed this entry in the meantime. Nothing was overwritten.',
            reopen: `Entry ${facts.id} is "${facts.status_now}". Changing it takes that back. Only with an order for it: save({id: ${facts.id}, reopen: true}).`,
        };
        throw new Stop(known[code] || `Nothing was saved. ${reason}`.trim(), {
            code, status_code: response.status, problems: list.map(problem => [problem.place, problem.message].filter(Boolean).join(': ')), ...facts,
        });
    }

    const editorPath = (type, id, code) => `/de/studio/${TYPES[type] === undefined ? '' : (PUBLIC[type] ? 'content/' : '') + TYPES[type]}/${id || 'new'}/?content=${code}`;

    async function editor(type, id, code) {
        const path = editorPath(type, id, code);
        const loaded = await page(path);
        const form = loaded.document.querySelector('#editor-form');
        if (!form) throw new Stop('The editor did not open.', {path});
        return {path, form, document: loaded.document};
    }

    function problems(doc) {
        const found = [...doc.querySelectorAll('[data-form-error], [data-field-error]')].map(node => {
            const field = node.closest('[data-field]');
            return (field ? `${field.dataset.field}: ` : '') + clean(node.textContent);
        });
        const conflict = doc.querySelector('button[name=overwrite]');
        if (conflict) found.unshift('Somebody else changed this entry in the meantime. Nothing was overwritten.');
        return found;
    }

    async function send(path, data) {
        const sent = await page(path, {method: 'POST', body: data});
        if (!sent.response.ok) throw new Stop('Nothing was saved.', {status_code: sent.response.status, problems: problems(sent.document)});
        return sent;
    }

    /** Name of the account that is signed in, as the Studio shows it in its menu. */
    async function account() {
        const home = await page('/de/studio/');
        const link = home.document.querySelector('a.studio-menu-link[href$="/account/dashboard/"]');
        return {name: link ? clean(link.textContent) : '', expected: ACCOUNT};
    }

    async function rightAccount() {
        const {name} = await account();
        if (name !== ACCOUNT) throw new Stop(`Signed in as "${name || 'unknown'}", not as "${ACCOUNT}". Nothing was saved. A person has to change the account.`, {account: name});
    }

    // --- reading ----------------------------------------------------------------

    function choices(form, name) {
        return [...form.querySelectorAll(`input[name="settings-${name}"]`)].map(input => ({
            id: input.value, label: clean(input.closest('label').textContent), chosen: input.checked,
        }));
    }

    async function rows(type, words) {
        const base = PUBLIC[type] ? `/de/studio/content/${TYPES[type]}/?scope=all&q=` : `/de/studio/${TYPES[type]}/?q=`;
        const list = await page(base + encodeURIComponent(words.slice(0, 100)));
        return [...list.document.querySelectorAll('.studio-list > li')].map(row => {
            const link = row.querySelector('.studio-row-title');
            const badge = row.querySelector('.studio-row-side .badge');
            return {
                id: Number((link.getAttribute('href').match(/\/(\d+)\//) || [])[1]),
                title: clean(link.textContent),
                about: [...row.querySelectorAll('.studio-row-meta span')].map(node => clean(node.textContent)),
                missing: [...row.querySelectorAll('.studio-lang.is-missing [aria-hidden]')].map(node => clean(node.textContent)),
                status: badge ? STATUS[clean(badge.textContent)] || clean(badge.textContent) : '',
            };
        });
    }

    /** Entries that match one of the words or titles, of all authors the account may see. */
    async function find(type, ...words) {
        const found = new Map();
        for (const word of words.filter(Boolean)) for (const row of await rows(type, word)) found.set(row.id, row);
        return [...found.values()];
    }

    function stored(form, type) {
        const value = name => (form.elements[name] ? form.elements[name].value : undefined);
        if (type === 'term') {
            const linked = form.elements['settings-translation_of'];
            return {
                title: value('settings-term'), slug: value('settings-slug'), topic: value('settings-category'),
                short: value('settings-short_definition'), body: value('settings-long_definition'), linked: linked ? linked.value : '',
            };
        }
        if (type === 'tool') {
            return {
                title: value('text-name'), intro: value('text-short_description'), body: value('text-long_description'),
                slug: value('settings-slug'), vendor: value('settings-vendor'), website: value('settings-website'),
                pricing_model: value('settings-pricing_model'), free_tier: form.elements['settings-free_tier'].checked ? 'yes' : 'no',
                prompt_input: value('settings-prompt_input'),
                languages: value('settings-languages'), categories: choices(form, 'categories').filter(c => c.chosen).map(c => c.label),
            };
        }
    }

    /** One language of an exported entry, in the shape of a loaded draft. */
    function inLanguage(entry, code) {
        const {categories, tools, tags, starter, sections} = entry;
        const result = {...entry[code], categories, tools, tags, starter};
        if (sections) result.sections = sections.map(section => ({title: '', body: '', ...section[code]}));
        return result;
    }

    /** One language of an entry as the Studio has it now. */
    async function read(type, id, code) {
        if (PUBLIC[type]) {
            const {entry, status, planned, author} = await exported(type, id);
            return {id, status, planned, author, text: inLanguage(entry, code)};
        }
        const {form} = await editor(type, id, code);
        return {id, status: 'public', planned: '', text: stored(form, type)};
    }

    // Stored HTML may be written differently (entities, attribute order). What counts is
    // structure and text.
    function shape(html) {
        const body = new DOMParser().parseFromString(html || '', 'text/html').body;
        return [...body.querySelectorAll('*')].map(node => node.tagName + (node.getAttribute('href') || '')).join(' ') + '|' + clean(body.textContent);
    }

    function differences(wanted, found, type) {
        const list = [];
        for (const [name, value] of Object.entries(wanted)) {
            if (['type', 'record', 'language', 'sections', 'starter'].includes(name)) continue;
            if (type === 'term' && ['categories', 'tools', 'tags'].includes(name)) continue;
            if (type === 'tool' && ['tools', 'tags'].includes(name)) continue;
            if (type === 'prompt' && name === 'categories') continue;
            if (type !== 'prompt' && name === 'tags') continue;
            const actual = found[name];
            if (Array.isArray(value)) {
                const [a, b] = [value, actual || []].map(items => items.map(item => clean(item).toLowerCase()).sort().join('\n'));
                if (a !== b) list.push(`${name}: wanted [${value}], stored [${actual}]`);
            } else if (['intro', 'body', 'outro'].includes(name) ? shape(value) !== shape(actual) : clean(value) !== clean(actual)) {
                if (name === 'slug' && !value) continue;
                list.push(name);
            }
        }
        if (wanted.sections) {
            const [a, b] = [wanted.sections, found.sections || []].map(items => items.map(item => clean(item.title) + shape(item.body)));
            if (a.length !== b.length) list.push(`sections: wanted ${a.length}, stored ${b.length}`);
            else a.forEach((text, index) => { if (text !== b[index]) list.push(`section ${index + 1}`); });
            if (wanted.starter !== undefined && wanted.starter !== found.starter) list.push('starter');
        }
        return list;
    }

    // --- writing ------------------------------------------------------------------

    /** Take over one language, as printed by "draft.py js". */
    function load(part) {
        if (parts.type && (parts.type !== part.type || parts.titles[part.language] !== undefined)) parts = {};
        parts.type = part.type;
        parts.titles = {...parts.titles, [part.language]: part.title};
        parts[part.language] = part;
        return {loaded: LANGUAGES.filter(code => parts[code]), titles: parts.titles, characters: JSON.stringify(part).length};
    }

    function ready(kinds) {
        const missing = LANGUAGES.filter(code => !parts[code]);
        if (missing.length) throw new Stop(`Not loaded yet: ${missing}`);
        if (!kinds.includes(parts.type)) throw new Stop(`This function is not for the type ${parts.type}.`);
        return parts;
    }

    function choose(form, data, name, wanted) {
        const available = choices(form, name);
        data.delete(`settings-${name}`);
        const unknown = [];
        for (const label of wanted) {
            const match = available.filter(choice => same(choice.label, label));
            if (match.length === 1) data.append(`settings-${name}`, match[0].id);
            else unknown.push(`${label}${match.length ? ' (more than once)' : ''}`);
        }
        if (unknown.length) throw new Stop(`Not in the Studio: ${name}: ${unknown.join(', ')}. Nothing was saved.`, {available: available.map(choice => choice.label)});
    }

    /** Both loaded languages as one entry of the import; ``stored`` is the entry to change. */
    function entryOf({type, de, en}, stored) {
        const entry = {type, tools: de.tools};
        if (type === 'prompt') entry.tags = de.tags; else entry.categories = de.categories;
        for (const part of [de, en]) {
            entry[part.language] = {};
            for (const name of ['title', 'slug', 'persona', 'intro', 'body', 'outro']) if (part[name] !== undefined) entry[part.language][name] = part[name];
        }
        if (type === 'guide') {
            if (de.starter !== undefined) entry.starter = de.starter;
            // A draft does not know the numbers of stored sections: the first stays the first.
            const before = stored ? stored.sections : [];
            entry.sections = de.sections.map((section, index) => ({...(before[index] && {id: before[index].id}), de: section, en: en.sections[index]}));
            if (stored) entry.remove_sections = before.slice(de.sections.length).map(section => section.id);
        }
        return stored ? {...entry, id: stored.id, token: stored.token} : entry;
    }

    const where = (type, id) => LANGUAGES.map(code => `${location.origin}${editorPath(type, id, code)}`);

    /**
     * Save both languages as one draft, together or not at all.
     *   save()                       new entry; the same one once more only reports it ("exists")
     *   save({id: 12})               change entry 12
     *   save({id: 12, reopen: true}) also if that takes back a submission or an approval
     */
    async function save({id = null, reopen = false} = {}) {
        const loaded = ready(Object.keys(PUBLIC));
        const {type, de} = loaded;
        const target = id || (de.record !== 'new' ? Number(de.record) : null);
        const before = target ? await exported(type, target) : null;
        const sent = await transfer({...entryOf(loaded, before && before.entry), reopen}, 'draft');
        const result = {result: sent.result, status_before: before ? before.status : 'new', new_tags: sent.new_tags, ...await verify(type, sent.id)};
        const author = before ? before.author : ACCOUNT;
        if (result.author !== author) throw new Stop(`Saved, but the author is "${result.author}" and should be "${author}". Do not submit; report it.`, result);
        return result;
    }

    /** Compare what is stored with what was loaded, and who is shown as the author. */
    async function verify(type, id) {
        if (!PUBLIC[type]) throw new Stop('Only for guides, examples and prompts. savePublic() compares terms and tools itself.');
        return compared(type, id, await exported(type, id));
    }

    function compared(type, id, {entry, status, author, planned}) {
        const result = {id, status, author, languages: {}, addresses: where(type, id)};
        if (planned) result.planned = planned;
        for (const code of LANGUAGES) {
            if (!entry[code] || !entry[code].title) result.languages[code] = ['missing'];
            else result.languages[code] = parts[code] ? differences(parts[code], inLanguage(entry, code), type) : ['nothing loaded to compare with'];
        }
        result.complete = Object.values(result.languages).every(list => !list.length);
        return result;
    }

    /** Submit for review. Only a draft that is stored exactly as loaded. */
    async function submit(type, id) {
        const stored = await exported(type, id);
        const checked = compared(type, id, stored);
        if (!checked.complete) throw new Stop('Not submitted: the stored text is not the reviewed one.', checked);
        if (!['draft', 'rework'].includes(checked.status)) throw new Stop(`Not submitted: the status is "${checked.status}".`, checked);
        // Names no text, only the state just compared: whatever is saved in between is not submitted.
        const {status} = await transfer({type, id, token: stored.entry.token}, 'submit');
        if (status !== 'review') throw new Stop('The Studio did not accept the submission.', {id, status});
        return {id, status, author: checked.author, addresses: checked.addresses};
    }

    /**
     * Terms and tools are online as soon as they are saved. "order" is the sentence with which
     * a person ordered exactly this public change.
     */
    async function savePublic({order = '', id = null} = {}) {
        const {type, de, en} = ready(['term', 'tool']);
        if (clean(order).length < 15) throw new Stop('This would be public at once. It needs the order of a person for exactly this change.');
        await rightAccount();
        const given = id || (de.record === 'new' ? null : de.record);
        const ids = given ? String(given).split('/').map(Number) : [null, null];
        if (type === 'tool') ids[1] = ids[0];
        for (const [index, part] of [de, en].entries()) {
            if (ids[index]) continue;
            const matches = (await find(type, part.title.replace(/\s*\(.*\)$/, ''))).filter(row => same(row.title, part.title));
            if (matches.length) throw new Stop('There is already an entry with this name. Nothing was saved.', {matches});
        }
        const done = [];
        for (const [index, part] of [de, en].entries()) {
            const {path, form} = await editor(type, ids[index], part.language);
            const data = new FormData(form);
            const set = (name, value) => { if (value !== undefined) data.set(name, value); };
            if (type === 'term') {
                set('settings-term', part.title); set('settings-slug', part.slug); set('settings-category', part.topic);
                set('settings-short_definition', part.short); set('settings-long_definition', part.body);
                if (index === 1) set('settings-translation_of', String(ids[0]));
            } else {
                set('text-name', part.title); set('text-short_description', part.intro); set('text-long_description', part.body);
                for (const name of ['slug', 'vendor', 'website', 'pricing_model', 'prompt_input', 'languages']) set(`settings-${name}`, part[name]);
                if (part.free_tier !== undefined) { data.delete('settings-free_tier'); if (part.free_tier === 'yes') data.set('settings-free_tier', 'on'); }
                choose(form, data, 'categories', part.categories);
            }
            try {
                const sent = await send(path, data);
                ids[index] = ids[index] || Number((sent.response.url.match(/\/(\d+)\//) || [])[1]);
                if (type === 'tool') ids[1] = ids[0];
                done.push(part.language);
            } catch (error) {
                error.details = {...error.details, ids, saved_languages: done, failed_language: part.language};
                throw error;
            }
        }
        const result = {ids, public: true, languages: {}, addresses: []};
        for (const [index, code] of LANGUAGES.entries()) {
            const now = await read(type, ids[index], code);
            result.languages[code] = differences(parts[code], now.text, type);
            result.addresses.push(location.origin + editorPath(type, ids[index], code));
            if (type === 'term' && now.text.linked !== String(ids[1 - index])) result.languages[code].push('not linked to the other language');
        }
        result.complete = Object.values(result.languages).every(list => !list.length);
        return result;
    }

    /** Names the settings of a type offer, exactly as they have to be written. */
    async function options(type) {
        const {form} = await editor(type, null, 'de');
        const topics = form.ownerDocument.querySelectorAll('#glossary-topics option');
        const tagField = form.elements['settings-tags'];
        const used = tagField ? clean(tagField.closest('[data-field]').textContent).match(/(?:Already in use|Schon verwendet|Bereits verwendet|Bereits in Gebrauch): (.*?)\.(?:\s|$)/) : null;
        return {tags: used ? used[1].split(', ') : [], categories: choices(form, 'categories').map(c => c.label), tools: choices(form, 'tools').map(c => c.label), topics: [...topics].map(o => o.value)};
    }

    return {
        load, account: answer(account), find: answer(async (...values) => ({entries: await find(...values)})), options: answer(options), read: answer(read),
        save: answer(save), verify: answer(verify), submit: answer(submit), savePublic: answer(savePublic),
    };
})();
'MentoroStudio ready';
