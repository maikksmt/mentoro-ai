/*
 * Helper for the MentoroAI Studio. Runs in a browser tab that is signed in to the
 * Studio and uses the Studio's own forms, with their permissions, conflict checks and
 * version history. It can look things up, save drafts and submit them for review.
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

    async function page(path, options) {
        let response;
        try {
            response = await fetch(path, {credentials: 'same-origin', ...options});
        } catch (error) {
            const writing = options && options.method === 'POST';
            throw new Stop(writing
                ? 'The connection failed while saving. Whether it was saved is unknown: look with find() before trying again.'
                : `The connection failed: ${error.message}`, {unknown_result: Boolean(writing)});
        }
        const documentOf = new DOMParser().parseFromString(await response.text(), 'text/html');
        if (response.url.includes('/accounts/login/')) throw new Stop('Not signed in to the Studio. A person has to sign in.');
        if (response.status === 403) throw new Stop('This account may not do that (403).', {status_code: 403});
        if (response.status === 404) throw new Stop('Not found, or it belongs to somebody else (404).', {status_code: 404});
        if (response.status >= 500) throw new Stop(`The Studio reported an error (${response.status}).`, {status_code: response.status});
        return {response, document: documentOf};
    }

    const editorPath = (type, id, code) => `/de/studio/${TYPES[type] === undefined ? '' : (PUBLIC[type] ? 'content/' : '') + TYPES[type]}/${id || 'new'}/?content=${code}`;

    async function editor(type, id, code) {
        const path = editorPath(type, id, code);
        const loaded = await page(path);
        const form = loaded.document.querySelector('#editor-form');
        if (!form) throw new Stop('The editor did not open.', {path});
        return {path, form, document: loaded.document};
    }

    const messages = doc => [...doc.querySelectorAll('[data-messages] [role]')].map(node => clean(node.textContent));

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

    /** Who is shown as the author of an entry. */
    async function authorOf(type, id) {
        const preview = await page(`/de/studio/content/${TYPES[type]}/${id}/preview/de/`);
        const author = preview.document.querySelector('.detail-meta > span');
        return author ? clean(author.textContent).replace(/^(Autor(:in)?|Author):?\s*/, '') : '';
    }

    // --- reading ----------------------------------------------------------------

    function choices(form, name) {
        return [...form.querySelectorAll(`input[name="settings-${name}"]`)].map(input => ({
            id: input.value, label: clean(input.closest('label').textContent), chosen: input.checked,
        }));
    }

    function state(doc) {
        const badge = doc.querySelector('.studio-editor-bar .badge');
        return badge ? STATUS[clean(badge.textContent)] || clean(badge.textContent) : 'new';
    }

    const planned = doc => {
        const badge = [...doc.querySelectorAll('.studio-editor-bar .badge-info.badge-outline')][0];
        return badge ? clean(badge.textContent) : '';
    };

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
        const result = {};
        for (const name of ['title', 'slug', 'persona', 'intro', 'body', 'outro']) {
            if (value(`text-${name}`) !== undefined) result[name] = value(`text-${name}`);
        }
        for (const name of ['categories', 'tools']) result[name] = choices(form, name).filter(c => c.chosen).map(c => c.label);
        if (type === 'prompt') result.tags = (value('settings-tags') || '').split(',').map(clean).filter(Boolean);
        if (type === 'guide') {
            result.starter = form.elements['settings-is_starter'].checked;
            result.sections = sectionKeys(form).map(key => ({title: value(`section-${key}-title`), body: value(`section-${key}-body`)}));
        }
        return result;
    }

    const sectionKeys = form => [...form.querySelectorAll('input[name=section]')].map(input => input.value);

    /** One language of an entry as the Studio has it now. */
    async function read(type, id, code) {
        const {form, document: doc} = await editor(type, id, code);
        return {id, status: PUBLIC[type] ? state(doc) : 'public', planned: planned(doc), text: stored(form, type)};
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
            if (Boolean(wanted.starter) !== Boolean(found.starter)) list.push('starter');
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

    function fill(form, part) {
        const data = new FormData(form);
        const set = (name, value) => { if (form.elements[name] && value !== undefined) data.set(name, value); };
        for (const name of ['title', 'slug', 'persona', 'intro', 'body', 'outro']) set(`text-${name}`, part[name]);
        if (part.type !== 'prompt') choose(form, data, 'categories', part.categories);
        choose(form, data, 'tools', part.tools);
        if (part.type === 'prompt') set('settings-tags', part.tags.join(', '));
        if (part.type === 'guide') {
            data.delete('settings-is_starter');
            if (part.starter) data.set('settings-is_starter', 'on');
            const existing = sectionKeys(form);
            data.delete('section');
            part.sections.forEach((section, index) => {
                const key = existing[index] || `new-${index + 1}`;
                data.append('section', key);
                data.set(`section-${key}-title`, section.title);
                data.set(`section-${key}-body`, section.body);
            });
            for (const key of existing.slice(part.sections.length)) {
                for (const name of [...data.keys()]) if (name.startsWith(`section-${key}-`)) data.delete(name);
            }
        }
        return data;
    }

    async function taken(type, part) {
        const response = await fetch(`/${part.language}/${PUBLIC[type]}/${part.slug}/`, {credentials: 'omit'});
        return response.ok;
    }

    const where = (type, id) => LANGUAGES.map(code => `${location.origin}${editorPath(type, id, code)}`);

    /**
     * Save both languages as one draft.
     *   save()                       new entry; stops if there is one with the same title or address
     *   save({id: 12})               change entry 12, or continue an interrupted transfer
     *   save({id: 12, reopen: true}) also if that takes back a submission or an approval
     */
    async function save({id = null, reopen = false} = {}) {
        const {type, de, en} = ready(Object.keys(PUBLIC));
        await rightAccount();
        const target = id || (de.record !== 'new' ? Number(de.record) : null);
        let before = 'new';
        let author = ACCOUNT;
        if (target) {
            const opened = await editor(type, target, 'de');
            before = state(opened.document);
            if (['review', 'approved'].includes(before) && !reopen) {
                throw new Stop(`Entry ${target} is "${before}". Changing it takes that back. Only with an order for it: save({id: ${target}, reopen: true}).`, {status: before, planned: planned(opened.document)});
            }
            if (before === 'archived') throw new Stop(`Entry ${target} is archived.`, {status: before});
            author = await authorOf(type, target);
        } else {
            const matches = (await find(type, de.title, en.title)).filter(row => same(row.title, de.title) || same(row.title, en.title));
            const online = [];
            for (const part of [de, en]) if (await taken(type, part)) online.push(`/${part.language}/${PUBLIC[type]}/${part.slug}/`);
            if (matches.length || online.length) {
                throw new Stop('There is already an entry with this title or address. Nothing was saved. If it is your own interrupted transfer, continue with save({id: …}).', {matches, online});
            }
        }
        let saved = target;
        const done = [];
        for (const part of [de, en]) {
            try {
                const {path, form} = await editor(type, saved, part.language);
                const sent = await send(path, fill(form, part));
                saved = saved || Number((sent.response.url.match(/\/(\d+)\//) || [])[1]);
                if (!saved) throw new Stop('Saved, but the number of the entry is unknown. Look with find().', {unknown_result: true});
                done.push(part.language);
            } catch (error) {
                error.details = {...error.details, id: saved, saved_languages: done, failed_language: part.language};
                throw error;
            }
        }
        const result = await verify(type, saved);
        if (result.author !== author) throw new Stop(`Saved, but the author is "${result.author}" and should be "${author}". Do not submit; report it.`, result);
        return {...result, status_before: before};
    }

    /** Compare what is stored with what was loaded, and who is shown as the author. */
    async function verify(type, id) {
        const result = {id, languages: {}, addresses: where(type, id)};
        for (const code of LANGUAGES) {
            const now = await read(type, id, code);
            result.status = now.status;
            if (now.planned) result.planned = now.planned;
            result.languages[code] = parts[code] ? differences(parts[code], now.text, type) : ['nothing loaded to compare with'];
            if (!now.text.title) result.languages[code] = ['missing'];
        }
        if (PUBLIC[type]) result.author = await authorOf(type, id);
        result.complete = Object.values(result.languages).every(list => !list.length);
        return result;
    }

    /** Submit for review. Only a draft that is stored exactly as loaded. */
    async function submit(type, id) {
        await rightAccount();
        const checked = await verify(type, id);
        if (!checked.complete) throw new Stop('Not submitted: the stored text is not the reviewed one.', checked);
        if (!['draft', 'rework'].includes(checked.status)) throw new Stop(`Not submitted: the status is "${checked.status}".`, checked);
        const {document: doc} = await editor(type, id, 'de');
        const sent = await send(`/de/studio/content/${TYPES[type]}/${id}/action/submit_for_review/`, new FormData(doc.querySelector('#workflow-form')));
        const now = await read(type, id, 'de');
        if (now.status !== 'review') throw new Stop('The Studio did not accept the submission.', {id, status: now.status, messages: messages(sent.document)});
        return {id, status: now.status, author: checked.author, addresses: checked.addresses};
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
