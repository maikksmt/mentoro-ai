// The Prompt Studio: from a task, an existing prompt or a template to a
// finished one, and proof that nothing of it leaves the browser.
const assert = require('assert');
const fs = require('fs');
const {BASE, contrast, launch, openPage, play, refuseCookies, signIn, switchLanguage} = require('./browser');

const WIDTHS = [320, 390, 768, 1024, 1440];
const STORAGE_KEY = 'mentoroai-prompt-studio';
// Appears in everything a visitor types here, so that it is found wherever it goes.
const SECRET = 'Zebrafink7431';
const PASSWORD = `vier ${SECRET} Worte`;
const TEMPLATE = '/de/prompts/besprechung-vorbereiten-de/';

const path = page => new URL(page.url()).pathname;
const follow = (page, link) => Promise.all([page.waitForNavigation(), link.click()]);
const output = page => page.locator('[data-ps-output]').innerText();
const statusText = page => page.locator('#ps-status').innerText();
const says = (page, text) => page.locator('#ps-status', {hasText: text}).waitFor();
const finding = (page, text) => page.locator('.ps-finding', {hasText: text});
const settled = page => page.waitForTimeout(250);
const excess = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const stored = page => page.evaluate(key => localStorage.getItem(key), STORAGE_KEY);

async function studio(page, address = '/de/prompt-studio/') {
    // From a neutral page, so that a leftover project never asks to be kept.
    await page.goto('about:blank');
    await page.goto(BASE + address);
    await page.waitForSelector('#prompt-studio:not([hidden])');
}

async function copied(page, selector) {
    await page.evaluate(() => { window.copied = null; });
    await page.locator(`${selector}:visible`).first().click();
    await page.waitForFunction(() => window.copied !== null);
    return page.evaluate(() => window.copied);
}

const copyPrompt = page => copied(page, '[data-ps-copy]');
const advanced = page => page.locator('.ps-switch label', {has: page.locator('[value=advanced]')}).click();
const answer = (page, name) => page.locator('#ps-dialog[open] button', {hasText: name}).click();

async function enterPassword(page, again = true) {
    await page.fill('#ps-password', PASSWORD);
    if (again) await page.fill('#ps-password-again', PASSWORD);
    await page.press('#ps-password', 'Enter');
    await page.waitForSelector('#ps-dialog:not([open])', {state: 'attached'});
}

// Clicks, because the box follows a moment later, when the project is stored.
async function store(page, {password = false} = {}) {
    await openFold(page, 'ps-files');
    await page.click('#ps-store');
    if (password) await enterPassword(page);
    await page.waitForFunction(() => document.querySelector('#ps-store').checked);
}

async function unstore(page) {
    await page.click('#ps-store');
    await page.waitForFunction(() => !document.querySelector('#ps-store').checked);
}

// Waits until what was typed last lies in the storage.
async function storing(page, action) {
    const before = await stored(page);
    await action();
    await page.waitForFunction(([key, value]) => localStorage.getItem(key) !== value, [STORAGE_KEY, before]);
}

// Every page whose state is reported when a flow fails.
const watched = [];

async function device(browser) {
    const page = await signIn(browser, 'normal');
    watched.push(page);
    await refuseCookies(page);
    page.on('dialog', dialog => dialog.accept());
    return page;
}

// A signed-in user who starts with the storage in the account switched off, or on and empty.
async function accountUser(browser, {enable = false} = {}) {
    const user = await device(browser);
    await user.goto(`${BASE}/de/account/dashboard/`);
    const button = text => user.locator('#prompt-storage button', {hasText: text});
    if (await button('Ausschalten und löschen').count()) {
        await user.check('#prompt-storage [name=confirm]');
        await button('Ausschalten und löschen').click();
    }
    // The page comes back at the same address with a fragment, and WebKit once reported no
    // navigation for that. What the page offers now says that the answer has arrived.
    await button('Speicherung in meinem Konto erlauben').waitFor();
    if (enable) {
        await button('Speicherung in meinem Konto erlauben').click();
        await button('Ausschalten und löschen').waitFor();
    }
    await user.waitForLoadState();
    return user;
}

// The connection of the page to the account: 'cut', 'answers lost' or 'fine'. Inside the page,
// because the service worker of the site keeps WebKit from passing requests to page.route().
function connection(page, state) {
    return page.evaluate(wanted => {
        window.realFetch ??= window.fetch;
        window.fetch = wanted === 'fine' ? window.realFetch : async (...args) => {
            if (wanted === 'answers lost') await window.realFetch(...args);
            throw new TypeError('network');
        };
    }, state);
}

async function openFold(page, id) {
    if (!await page.locator(`#${id}`).evaluate(element => element.open)) await page.click(`#${id} > summary`);
}

async function fill(page, values) {
    for (const [key, value] of Object.entries(values)) {
        const input = page.locator(`#ps-field-${key}`);
        const group = input.locator('xpath=ancestor::details[1]');
        if (await group.count()) await openFold(page, await group.getAttribute('id'));
        await input.fill(value);
    }
    await settled(page);
}

async function download(page, selector) {
    const [file] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
    return {name: file.suggestedFilename(), text: fs.readFileSync(await file.path(), 'utf8')};
}

const importText = (page, text) => page.setInputFiles('#ps-import', {name: 'projekt.json', mimeType: 'application/json', buffer: Buffer.from(text)});

// Everything the page asks the network for, also from workers and beacons.
function listen(page) {
    const seen = [];
    page.context().on('request', request => seen.push(JSON.stringify([request.method(), request.url(), request.headers(), request.postData()])));
    page.on('websocket', socket => seen.push(`websocket ${socket.url()}`));
    return seen;
}

const flows = [
    ['a newcomer gets from a task to a prompt and understands the hints', async ({page}) => {
        await studio(page);
        assert.equal(await page.locator('[data-ps-copy]:visible').first().isDisabled(), true);
        await fill(page, {task: 'Schreib eine E-Mail, die unser Treffen von Dienstag auf Donnerstag verlegt.'});
        assert.equal(await finding(page, '„Gewünschtes Ergebnis“ ist noch offen').count(), 1);
        await page.selectOption('#ps-profile', 'writing');
        await fill(page, {audience: 'Kolleginnen und Kollegen', tone: 'freundlich und knapp', context: 'Der Raum ist doppelt gebucht.'});
        assert.equal(await finding(page, '„Zielgruppe“').count(), 0);
        const text = await copyPrompt(page);
        for (const part of ['von Dienstag auf Donnerstag', 'Kolleginnen und Kollegen', 'freundlich und knapp', 'Der Raum ist doppelt gebucht.']) {
            assert(text.includes(part), part);
        }
        // No heading without content, nothing invented, no score.
        assert(!/##[^\n]*\n\n(##|$)/.test(text));
        assert.equal((text.match(/^## /gm) || []).length, await page.locator('.ps-part').count());
        assert(!/\d+\s*%|Punkte|Score/.test(await page.locator('#ps-check-body').innerText()));
        assert((await page.locator('#ps-check-body').innerText()).includes('nicht von einer KI'));
    }],
    ['a suggestion is changed, applied and taken back', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Recherchiere, wie sich der Anteil von Wärmepumpen in Neubauten entwickelt hat.'});
        await page.selectOption('#ps-profile', 'research');
        await settled(page);
        const hint = page.locator('.ps-finding', {has: page.locator('textarea')}).first();
        const title = await hint.locator('.font-medium').innerText();
        await hint.locator('textarea').fill('Nur Zahlen des Statistischen Bundesamts.');
        await hint.locator('button', {hasText: 'Übernehmen'}).click();
        await says(page, 'Übernommen');
        assert((await output(page)).includes('Nur Zahlen des Statistischen Bundesamts.'));
        await page.click('#ps-undo');
        assert(!(await output(page)).includes('Statistischen Bundesamts'));
        const again = finding(page, title);
        await again.locator('button', {hasText: 'Ausblenden'}).click();
        assert.equal(await again.count(), 0);
        await page.locator('#ps-check-body button', {hasText: 'ausgeblendeten Hinweis'}).click();
        assert.equal(await finding(page, title).count(), 1);
    }],
    ['an existing prompt is revised beside its original', async ({page}) => {
        const original = 'Schreib was Schönes über unseren Verein.\n\n  - gut\n  - kurz   und knackig\n';
        await studio(page, '/de/prompt-studio/#improve');
        await page.fill('#ps-paste', original);
        await page.click('#ps-paste-start');
        await settled(page);
        assert(await finding(page, 'Wörter mit Spielraum').count());
        await fill(page, {base: original.replace('was Schönes', 'einen Text mit höchstens 120 Wörtern')});
        await openFold(page, 'ps-add');
        await fill(page, {context: 'Der Verein wird 50 Jahre alt.'});
        await page.click('#ps-view-diff');
        assert((await page.locator('.ps-diff ins').allInnerTexts()).join('\n').includes('120 Wörtern'));
        assert((await page.locator('.ps-diff del').allInnerTexts()).join('\n').includes('was Schönes'));
        await openFold(page, 'ps-original');
        assert.equal(await page.locator('#ps-original pre').textContent(), original);
        assert.equal(await copied(page, '#ps-original button.btn-outline'), original);
        await page.click('#ps-view-text');
        assert((await copyPrompt(page)).includes('50 Jahre alt'));
        while (await page.isEnabled('#ps-undo')) await page.click('#ps-undo');
        for (let step = 0; step < 2; step++) await page.click('#ps-redo');
        assert((await output(page)).includes('120 Wörtern'));
        await openFold(page, 'ps-original');
        await page.click('#ps-original button.btn-ghost');
        await says(page, 'Das Original ist wieder die Arbeitsfassung');
        assert.equal(await page.inputValue('#ps-field-base'), original);
        assert.match(await page.locator('[data-ps-version-count]').innerText(), /1 Version/);
    }],
    ['a developer writes an order for an agent, with exactly what was entered', async ({page}) => {
        const entries = {
            repository: 'Branch feature/export, Ordner reports', stack: 'Python 3.12, Django 5.2',
            constraints: 'CSV mit allen Spalten\nDatum als JJJJ-MM-TT', nonGoals: 'Keine Neugestaltung', tests: 'python manage.py test reports',
            forbidden: 'Kein Merge\nKein Deployment', acceptance: 'Alle Tests laufen durch', artifacts: 'Kurzer Bericht',
        };
        await studio(page);
        await page.selectOption('#ps-profile', 'agent');
        await advanced(page);
        await fill(page, {task: 'Ergänze einen CSV-Export.', ...entries});
        await openFold(page, 'ps-target');
        await page.locator('#ps-target-product').pressSequentially('Claude Code');
        // The tool says it all: nothing left to ask.
        assert.match(await page.locator('#ps-target').innerText(), /Passend zum Tool eingestellt: .*Anthropic/);
        assert.equal(await page.locator('#ps-target select').count(), 0);
        await settled(page);
        const text = await copyPrompt(page);
        for (const value of Object.values(entries).flatMap(entry => entry.split('\n'))) assert(text.includes(value), value);
        assert(!/CLAUDE\.md|https?:|\/plan/.test(text), 'a hint about the tool ended up in the prompt');
        assert(await page.locator('#ps-check-body a[href*="code.claude.com"]').count());
    }],
    ['a template with variables survives export and import unchanged', async ({page}) => {
        const code = 'def f():\n\tif x < 1:\n        return "{{nicht_ersetzen}}"\n\n\n# Ende ✓ „ß“ 👩‍💻 &amp; <b>';
        await studio(page);
        await advanced(page);
        await fill(page, {task: 'Erkläre {{thema}} für {{zielgruppe}}. Noch einmal: {{ thema }}.', context: code});
        await openFold(page, 'ps-variables');
        for (const name of ['thema', 'zielgruppe']) {
            await page.fill('#ps-variable-new', name);
            await page.press('#ps-variable-new', 'Enter');
        }
        await page.fill('#ps-variable-0-value', 'Zinsen\n  & „Kosten“ $& {{zielgruppe}}');
        await settled(page);
        assert.equal(await finding(page, 'Noch ohne Wert').count(), 1);
        const filled = await copyPrompt(page);
        assert.match(await statusText(page), /noch ohne Wert: \{\{zielgruppe\}\}/);
        assert.equal(filled.split('Zinsen\n  & „Kosten“ $& {{zielgruppe}}').length, 3);
        const template = await copied(page, '#ps-copy-template');
        assert(template.includes('{{thema}}') && !template.includes('Zinsen'));
        assert(template.includes(code));
        await openFold(page, 'ps-files');
        await page.fill('#ps-name', 'Zins/Erklärung: „v1“');
        const file = await download(page, '#ps-save-json');
        assert.match(file.name, /^[\w-]+\.json$/);
        assert.equal((await download(page, '#ps-save-txt')).text, filled);
        await studio(page);
        await openFold(page, 'ps-files');
        await importText(page, file.text);
        await says(page, 'Projekt importiert');
        assert.equal(await copyPrompt(page), filled);
        assert.equal(await copied(page, '#ps-copy-template'), template);
        assert.equal(await page.inputValue('#ps-name'), 'Zins/Erklärung: „v1“');
    }],
    ['tool and model can be chosen and left again without losing anything', async ({page}) => {
        await studio(page, '/de/prompt-studio/?tool=claude');
        assert.equal(new URL(page.url()).search, '');
        await fill(page, {task: 'Fasse den Text zusammen.', context: 'Für den Vorstand.'});
        const neutral = await output(page);
        await openFold(page, 'ps-target');
        assert.equal(await page.inputValue('#ps-target-product'), 'Claude');
        assert(await page.locator('#ps-check-body a[href*="platform.claude.com"]').count());
        assert.equal(await page.locator('#ps-target-family').count(), 0);
        await page.fill('#ps-target-product', 'Cursor');
        await page.selectOption('#ps-target-family', 'gpt');
        assert(await page.locator('#ps-check-body a[href*="chatgpt.com"]').count());
        await page.selectOption('#ps-target-family', 'other');
        await page.fill('#ps-target-model', 'Hausmodell 3');
        await page.selectOption('#ps-target-family', '');
        await page.fill('#ps-target-product', '');
        await settled(page);
        assert.equal(await output(page), neutral);
        assert.equal(await page.inputValue('#ps-target-mode'), 'chat');
        // An agent chosen for programming does not follow into writing.
        await page.selectOption('#ps-profile', 'code');
        await page.selectOption('#ps-target-mode', 'agent');
        await page.selectOption('#ps-profile', 'writing');
        assert.equal(await page.inputValue('#ps-target-mode'), 'chat');
        await studio(page, '/de/prompt-studio/?tool=gibt-es-nicht');
        await says(page, 'nicht im Katalog');
        assert.equal(await page.inputValue('#ps-target-product'), '');
    }],
    ['fields follow the area of use, and no entry disappears when it changes', async ({page}) => {
        await studio(page);
        await page.selectOption('#ps-profile', 'image');
        assert.equal(await page.locator('#ps-field-look').count(), 1);
        assert.equal(await page.locator('#ps-field-schema').count(), 0);
        await page.selectOption('#ps-profile', 'data');
        await advanced(page);
        assert.equal(await page.locator('#ps-field-schema').count(), 1);
        await fill(page, {task: 'Lies die Bestellungen aus.', schema: 'nummer: Text\nsumme: Zahl', answerFormat: 'JSON'});
        await page.selectOption('#ps-profile', 'general');
        assert((await page.locator('#ps-editor-body').innerText()).includes('summe: Zahl'));
        assert((await output(page)).includes('summe: Zahl'));
        await page.locator('button', {hasText: 'Als eigenen Abschnitt behalten'}).first().click();
        assert((await output(page)).includes('summe: Zahl'));
        await page.locator('.ps-switch label', {has: page.locator('[value=basic]')}).click();
        assert((await output(page)).includes('summe: Zahl'));
        assert((await page.locator('#ps-editor-body').innerText()).includes('aus dem erweiterten Editor'));
    }],
    ['a published template becomes a private copy and stays as it is', async ({page}) => {
        await page.goto(`${BASE}/de/`);
        await follow(page, page.locator('header nav a:visible', {hasText: 'Prompt Studio'}).first());
        await follow(page, page.locator('.ps-nav a', {hasText: 'Vorlagen'}));
        assert.equal(path(page), '/de/prompts/');
        await page.goto(BASE + TEMPLATE);
        const published = await copied(page, '.copy-btn');
        await follow(page, page.locator('a', {hasText: 'Im Prompt Studio anpassen'}));
        await says(page, 'Die veröffentlichte Vorlage bleibt unverändert');
        assert.equal(new URL(page.url()).search, '');
        const own = await page.inputValue('#ps-field-base');
        const lines = text => text.split('\n').filter(line => line.trim());
        assert.deepEqual(lines(own), lines(published));
        await fill(page, {base: `${own}\n${SECRET}`});
        // Reloading does not bring the template back over the visitor's text.
        assert.equal(await page.locator('#language-menu form:has([value=en]) [name=next]').inputValue().then(next => next.includes('template')), false);
        await page.locator('.ps-nav a', {hasText: 'Vorlagen'}).click();
        await answer(page, 'Ohne Speichern verlassen');
        await page.waitForURL('**/de/prompts/');
        await page.goto(BASE + TEMPLATE);
        assert.equal(await copied(page, '.copy-btn'), published);
        assert(!(await page.content()).includes(SECRET));
        await studio(page, '/de/prompt-studio/?template=gibt-es-nicht');
        await says(page, 'nicht verfügbar');
    }],
    ['the placeholders of a template are inputs from the start', async ({page}) => {
        await studio(page, '/de/prompt-studio/#improve');
        await page.fill('#ps-paste', 'Erkläre {{thema}} für {{zielgruppe}}.');
        await page.click('#ps-paste-start');
        await page.getByLabel('thema', {exact: true}).fill('Zinsen');
        await settled(page);
        assert.equal(await copyPrompt(page), 'Erkläre Zinsen für {{zielgruppe}}.');
        assert.match(await statusText(page), /noch ohne Wert: \{\{zielgruppe\}\}/);
        await finding(page, 'Noch ohne Wert').locator('button', {hasText: 'Zum Feld'}).click();
        assert.equal(await page.evaluate(() => document.activeElement.id), 'ps-variable-1-value');
        await page.keyboard.type('Kinder');
        await settled(page);
        assert.equal(await copyPrompt(page), 'Erkläre Zinsen für Kinder.');
        await advanced(page);
        assert.equal(await page.inputValue('#ps-variable-0-value'), 'Zinsen');
        assert.equal(await page.locator('#ps-variable-0-meaning').count(), 1);
    }],
    ['a test note leads to a new version and an order for another AI', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Schreib eine Produktbeschreibung.'});
        await page.click('#ps-version-save');
        await openFold(page, 'ps-versions');
        const form = page.locator('.ps-version details[id$=form]');
        await form.locator('summary').click();
        await form.locator('[id$=-note]').fill('Zu werblich, Maße fehlen.');
        await form.locator('select').first().selectOption('partly');
        await form.locator('button', {hasText: 'Notiz hinzufügen'}).click();
        await page.locator('[id^=ps-feedback-]').click();
        const order = await copied(page, '#ps-meta-copy');
        for (const part of ['Schreib eine Produktbeschreibung.', 'Zu werblich, Maße fehlen.', 'Teilweise']) assert(order.includes(part), part);
        await page.fill('#ps-meta-answer', 'Schreib eine sachliche Produktbeschreibung mit Maßen.');
        await page.click('#ps-meta-use');
        await says(page, 'Der überarbeitete Prompt ist die Arbeitsfassung');
        assert.equal(await page.locator('.ps-nav [aria-current]').innerText(), 'Verbessern');
        assert((await output(page)).includes('sachliche Produktbeschreibung mit Maßen'));
        await openFold(page, 'ps-versions');
        await page.locator('[id^=ps-version-compare-]').first().click();
        assert((await page.locator('.ps-comparison ins').allInnerTexts()).join().includes('sachliche'));
        await page.locator('[id^=ps-version-open-]').first().click();
        assert((await output(page)).includes('Schreib eine Produktbeschreibung.'));
    }],
    ['nothing a visitor enters leaves the browser or is kept without being asked for', async ({browser}) => {
        const page = await openPage(browser);
        // With consent to statistics, when most could leak.
        await page.goto(`${BASE}/de/`);
        await page.click('#klaro .cm-btn-accept-all, #klaro .cm-btn-accept');
        await page.goto('about:blank');
        const seen = listen(page);
        const errors = [];
        page.on('console', message => errors.push(message.text()));
        await studio(page);
        await advanced(page);
        await fill(page, {task: `Aufgabe ${SECRET}`, context: `mail@${SECRET}.example, https://${SECRET}.example/bild.png <img src="https://${SECRET}.example/x">`});
        await openFold(page, 'ps-target');
        await page.fill('#ps-target-product', `Tool ${SECRET}`);
        await page.click('#ps-version-save');
        await copyPrompt(page);
        await openFold(page, 'ps-files');
        await page.fill('#ps-name', `Projekt ${SECRET}`);
        await download(page, '#ps-save-json');
        await page.locator('.ps-nav a', {hasText: 'Verbessern'}).click();
        await page.fill('#ps-paste', `Alt ${SECRET}`);
        await page.click('#ps-paste-start');
        await settled(page);
        const kept = await page.evaluate(async () => JSON.stringify([
            {...localStorage}, {...sessionStorage}, document.cookie, document.title, location.href, history.state, window.name,
            indexedDB.databases ? await indexedDB.databases() : [], 'caches' in window ? await caches.keys() : [],
            window.dataLayer || [], [...document.querySelectorAll('meta')].map(meta => meta.content),
        ]));
        assert(!kept.includes(SECRET), kept);
        await store(page, {password: true});
        await says(page, 'Auf diesem Gerät gespeichert, verschlüsselt');
        assert(!(await stored(page)).includes(SECRET));
        await unstore(page);
        assert.equal(await stored(page), null);
        // Leaving the page sends nothing either, not even in the referrer.
        await store(page);
        assert(seen.length > 5);
        const foreign = seen.map(entry => (entry.startsWith('[') ? JSON.parse(entry)[1] : entry)).filter(url => !/^(blob|data):/.test(url) && !url.startsWith(BASE));
        assert.deepEqual(foreign, []);
        assert.deepEqual(seen.filter(entry => !/^\["GET"/.test(entry)), []);
        await follow(page, page.locator('.ps-nav a', {hasText: 'Vorlagen'}));
        assert.equal(path(page), '/de/prompts/');
        const leaks = seen.filter(entry => [SECRET, SECRET.toLowerCase(), Buffer.from(SECRET).toString('base64').slice(1, -3)].some(text => entry.includes(text)));
        assert.deepEqual(leaks, []);
        assert.deepEqual(errors.filter(text => text.includes(SECRET)), []);
        await page.context().close();
    }],
    ['stored projects come back after a reload and can be deleted', async ({page}) => {
        await studio(page);
        await fill(page, {task: `Erstes ${SECRET}`});
        await openFold(page, 'ps-files');
        await page.fill('#ps-name', 'Erstes Projekt');
        await page.click('#ps-store');
        // Too short, different, then right.
        await page.fill('#ps-password', 'kurz');
        await page.click('#ps-password-ok');
        await page.locator('#ps-password-problem', {hasText: 'mindestens 12 Zeichen'}).waitFor();
        await page.fill('#ps-password', PASSWORD);
        await page.fill('#ps-password-again', `${PASSWORD}!`);
        await page.click('#ps-password-ok');
        await page.locator('#ps-password-problem', {hasText: 'unterscheiden sich'}).waitFor();
        await enterPassword(page);
        await page.waitForFunction(() => document.querySelector('#ps-store').checked);
        await fill(page, {task: `Geändert ${SECRET}`});
        await page.click('#ps-new');
        await page.waitForFunction(() => !document.querySelector('#ps-field-task').value);
        await fill(page, {task: 'Zweites'});
        await store(page);
        await page.reload();
        await page.click('#ps-resume-open');
        await page.fill('#ps-password', 'nicht das richtige');
        await page.click('#ps-password-ok');
        await page.locator('#ps-password-problem', {hasText: 'passt nicht'}).waitFor();
        await enterPassword(page, false);
        const first = page.locator('.ps-stored li', {hasText: 'Erstes Projekt'}).locator('button', {hasText: 'Öffnen'});
        await page.locator('.ps-stored li', {hasText: 'Ohne Namen'}).locator('button', {hasText: 'Öffnen'}).click();
        await page.locator('[data-ps-output]', {hasText: 'Zweites'}).waitFor();
        // Opening another project right after typing loses nothing.
        await page.locator('#ps-field-task').evaluate((input, button) => {
            input.value = 'Zweites, eben noch ergänzt';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            button.click();
        }, await first.elementHandle());
        await page.locator('[data-ps-output]', {hasText: `Geändert ${SECRET}`}).waitFor();
        await page.locator('.ps-stored li', {hasText: 'Ohne Namen'}).locator('button', {hasText: 'Öffnen'}).click();
        await page.locator('[data-ps-output]', {hasText: 'Zweites, eben noch ergänzt'}).waitFor();
        await openFold(page, 'ps-files');
        await page.locator('.ps-stored li', {hasText: 'Erstes Projekt'}).locator('.ps-icon-button').click();
        await answer(page, 'Löschen');
        // The answer arrives a moment after the dialog has closed.
        await page.waitForFunction(() => document.querySelectorAll('.ps-stored li').length === 1);
        await page.click('#ps-stored-clear');
        await answer(page, 'Alle löschen');
        await page.waitForFunction(() => !document.querySelector('.ps-stored li'));
        assert.equal(await page.evaluate(key => localStorage.getItem(key), STORAGE_KEY), null);
        assert(!(await page.isChecked('#ps-store')));
        // A project that is no longer stored is not left behind silently.
        await fill(page, {task: 'Nur noch hier'});
        // After "delete all" a new password is chosen.
        await store(page, {password: true});
        await unstore(page);
        await page.locator('.ps-nav a', {hasText: 'Vorlagen'}).click();
        await answer(page, 'Hier bleiben');
        assert.equal(await page.inputValue('#ps-field-task'), 'Nur noch hier');
    }],
    ['other pages and tabs find no readable prompt and no way into the editor', async ({browser}) => {
        const page = await openPage(browser);
        await page.goto(`${BASE}/de/`);
        await page.click('#klaro .cm-btn-accept-all, #klaro .cm-btn-accept');
        const seen = listen(page);
        await studio(page);
        await fill(page, {task: `Aufgabe ${SECRET}`});
        await openFold(page, 'ps-files');
        await page.fill('#ps-name', `Projekt ${SECRET}`);
        await store(page, {password: true});
        const box = JSON.parse(await stored(page)).projects[0].body.data;
        // What a script of the tag manager could do on any other page.
        const other = await page.context().newPage();
        for (const address of ['/de/', '/de/prompts/', TEMPLATE, '/de/catalog/', '/de/guides/', '/de/legal/privacy/', '/en/prompts/']) {
            await other.goto(BASE + address);
            const found = await other.evaluate(async () => {
                const texts = [...Object.values({...localStorage}), ...Object.values({...sessionStorage}), document.cookie, document.referrer,
                    window.name, JSON.stringify(window.dataLayer || []), JSON.stringify(indexedDB.databases ? await indexedDB.databases() : [])];
                const vault = JSON.parse(localStorage.getItem('mentoroai-prompt-studio'));
                for (const {head, body} of vault.projects) {
                    for (const part of [head, body]) {
                        const bytes = Uint8Array.from(atob(part.data), character => character.charCodeAt(0));
                        texts.push(new TextDecoder().decode(bytes));
                        try {
                            texts.push(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text());
                        } catch { /* encrypted, so not a gzip file */ }
                    }
                }
                return texts.join('\n');
            });
            assert(found.includes('mentoroai-prompt-studio') || found.includes('"projects"'), address);
            assert(!found.includes(SECRET), address);
        }
        // Neither a frame nor a window opened from there gives access to the editor.
        await other.goto(`${BASE}/de/prompts/`);
        const [popup] = await Promise.all([other.context().waitForEvent('page'), other.evaluate(() => { window.held = window.open('/de/prompt-studio/', 'studio'); })]);
        await popup.waitForSelector('#prompt-studio:not([hidden])');
        assert.equal(await popup.evaluate(() => window.opener), null);
        const reached = await other.evaluate(() => {
            try {
                return Boolean(window.held.document?.querySelector('#prompt-studio'));
            } catch {
                return false;
            }
        });
        assert.equal(reached, false);
        const framed = await other.evaluate(() => new Promise(done => {
            const frame = document.createElement('iframe');
            frame.src = '/de/prompt-studio/';
            frame.onload = () => {
                try {
                    done(Boolean(frame.contentDocument?.querySelector('#prompt-studio')));
                } catch {
                    done(false);
                }
            };
            setTimeout(() => done(false), 3000);
            document.body.append(frame);
        }));
        assert.equal(framed, false);
        // No request of any tab carried the text or the stored data.
        assert(seen.length > 20);
        for (const text of [SECRET, encodeURIComponent(PASSWORD), box.slice(0, 40)]) assert.deepEqual(seen.filter(entry => entry.includes(text)), []);
        await page.context().close();
    }],
    ['deleting tells the truth, and no other tab brings a project back', async ({browser}) => {
        const page = await openPage(browser);
        await refuseCookies(page);
        await studio(page);
        await fill(page, {task: 'Stand eins'});
        await openFold(page, 'ps-files');
        await page.fill('#ps-name', 'Gemeinsam');
        await store(page, {password: true});
        // The browser refuses: the project is still there, and the page says so.
        await page.evaluate(() => {
            window.original = {removeItem: Storage.prototype.removeItem, setItem: Storage.prototype.setItem};
            Storage.prototype.removeItem = () => { throw new DOMException('denied', 'SecurityError'); };
        });
        for (const remove of [
            () => page.click('#ps-store'),
            async () => { await page.click('.ps-stored .ps-icon-button'); await answer(page, 'Löschen'); },
            async () => { await page.click('#ps-stored-clear'); await answer(page, 'Alle löschen'); },
        ]) {
            await page.evaluate(() => document.querySelector('#ps-status').replaceChildren());
            await remove();
            await says(page, 'konnte nicht gelöscht werden');
            assert(await page.isChecked('#ps-store'));
            assert.equal(await page.locator('.ps-stored li').count(), 1);
            assert(await stored(page));
        }
        await page.evaluate(() => Object.assign(Storage.prototype, window.original));
        // It is still being stored, too.
        await storing(page, () => fill(page, {task: 'Stand zwei'}));
        const other = await page.context().newPage();
        other.problems = page.problems;
        await studio(other);
        await other.click('#ps-resume-open');
        await enterPassword(other, false);
        await other.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await other.locator('[data-ps-output]', {hasText: 'Stand zwei'}).waitFor();
        // Typed here and deleted there at the same moment. The dialog is open before, because
        // a state that is stored in the meantime would be newer and rightly stay.
        await other.click('.ps-stored .ps-icon-button');
        await other.waitForSelector('#ps-dialog[open]');
        await page.fill('#ps-field-task', 'Stand drei');
        await answer(other, 'Löschen');
        await says(other, 'Von diesem Gerät gelöscht');
        await says(page, 'in einem anderen Tab gelöscht');
        assert(!(await page.isChecked('#ps-store')));
        await fill(page, {task: 'Stand vier'});
        await page.waitForTimeout(900);
        assert.equal(await stored(page), null);
        assert.equal(await page.inputValue('#ps-field-task'), 'Stand vier');
        // Asked for, it is stored again.
        await store(page);
        assert(await stored(page));
        assert.deepEqual(page.problems, []);
        await page.context().close();
    }],
    ['two tabs with the same project keep both states', async ({browser}) => {
        const page = await openPage(browser);
        await refuseCookies(page);
        await studio(page);
        await fill(page, {task: 'Gemeinsamer Anfang'});
        await store(page, {password: true});
        const other = await page.context().newPage();
        await studio(other);
        await other.click('#ps-resume-open');
        await enterPassword(other, false);
        await other.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await other.locator('[data-ps-output]', {hasText: 'Gemeinsamer Anfang'}).waitFor();
        await storing(other, () => fill(other, {task: 'Aus dem zweiten Tab'}));
        await fill(page, {task: 'Aus dem ersten Tab'});
        await says(page, 'in einem anderen Tab geändert');
        assert(!(await page.isChecked('#ps-store')));
        await store(page);
        await page.waitForFunction(() => document.querySelectorAll('.ps-stored li').length === 2);
        assert.equal(await other.inputValue('#ps-field-task'), 'Aus dem zweiten Tab');
        await page.context().close();
    }],
    ['full lists and texts not added yet are never lost silently', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Basis'});
        await openFold(page, 'ps-files');
        const file = JSON.parse((await download(page, '#ps-save-json')).text);
        // A field the area of use does not offer, and no room for another section.
        const full = structuredClone(file);
        Object.assign(full.project, {level: 'advanced', fields: {task: 'Basis', role: 'Rolle', priorKnowledge: `Vorwissen ${SECRET}`}});
        full.project.sections = Array.from({length: 30}, (_, index) => ({id: `s${index}`, title: `Abschnitt ${index}`, text: 'x'}));
        full.project.versions = Array.from({length: 40}, (_, index) => ({name: `V${index}`, state: {fields: {task: `T${index}`}}}));
        await importText(page, JSON.stringify(full));
        await says(page, 'Projekt importiert');
        const unused = page.locator('.ps-unused li', {hasText: SECRET});
        await unused.locator('button', {hasText: 'Als eigenen Abschnitt behalten'}).click();
        await says(page, 'kein Platz für einen weiteren eigenen Abschnitt');
        assert.equal(await unused.count(), 1);
        assert((await output(page)).includes(SECRET));
        // The list of versions is full: free text cannot be left behind there.
        await page.click('#ps-free-start');
        await page.fill('#ps-free', 'Eigener Text');
        await page.click('#ps-free-leave');
        await says(page, 'Die Versionsliste ist voll');
        assert.equal(await page.inputValue('#ps-free'), 'Eigener Text');
        // What waits beside the project counts when leaving or starting again.
        await studio(page);
        await fill(page, {task: 'Fertig'});
        await page.click('#ps-version-save');
        await openFold(page, 'ps-files');
        await download(page, '#ps-save-json');
        await openFold(page, 'ps-versions');
        await page.locator('.ps-version details summary').first().click();
        const parts = [['ps-meta', '#ps-meta-answer'], ['ps-meta', '#ps-meta-feedback'], ['ps-versions', '.ps-version textarea[id$=note]']];
        for (const [fold, selector] of parts) {
            await openFold(page, fold);
            await page.fill(selector, 'Noch nicht übernommen');
            await page.locator('.ps-nav a', {hasText: 'Vorlagen'}).click();
            await page.locator('#ps-dialog[open]', {hasText: 'noch nicht hinzugefügt'}).waitFor();
            await answer(page, 'Hier bleiben');
            await page.click('#ps-new');
            await page.locator('#ps-dialog[open]', {hasText: 'noch nicht hinzugefügt'}).waitFor();
            await answer(page, 'Abbrechen');
            assert.equal(await page.inputValue(selector), 'Noch nicht übernommen');
            await page.fill(selector, '');
        }
        // Undoing the start of an improvement gives the pasted text back.
        await page.locator('.ps-nav a', {hasText: 'Verbessern'}).click();
        await page.fill('#ps-paste', 'Mein alter Prompt');
        await page.click('#ps-paste-start');
        await page.click('#ps-undo');
        assert.equal(await page.inputValue('#ps-paste'), 'Mein alter Prompt');
        await page.fill('#ps-paste', '');
    }],
    ['damaged, foreign and hostile files change nothing', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Bleibt stehen.'});
        await openFold(page, 'ps-files');
        const {text: valid} = await download(page, '#ps-save-json');
        const broken = JSON.parse(valid);
        for (const [content, message] of [
            ['kein json', 'keine Projektdatei'], ['{"a": 1}', 'stammt nicht aus dem Prompt Studio'], ['[]', 'stammt nicht'],
            [JSON.stringify({...broken, version: 99}), 'neueren Version'],
            [JSON.stringify({...broken, project: {...broken.project, fields: {task: {toString: 1}}}}), 'beschädigt'],
            ['x'.repeat(20_000_001), 'größer als 20 MB'],
        ]) {
            await importText(page, content);
            await says(page, message);
            assert((await output(page)).includes('Bleibt stehen.'), message);
        }
        const attack = '<img src=x onerror="window.hacked=1"><script>window.hacked=1</script>{{constructor.constructor("window.hacked=1")()}}${window.hacked=1}';
        const hostile = JSON.parse(valid.replaceAll('Bleibt stehen.', JSON.stringify(attack).slice(1, -1)));
        hostile.project.name = attack.slice(0, 60);
        hostile.project.sections = [{id: 'a1', title: '<svg onload=window.hacked=1>', text: attack}];
        await importText(page, JSON.stringify(hostile));
        await says(page, 'Projekt importiert');
        await advanced(page);
        for (const id of ['ps-versions', 'ps-meta', 'ps-files']) await openFold(page, id);
        await page.click('#ps-version-save');
        await settled(page);
        assert((await copyPrompt(page)).includes(attack));
        assert.equal(await page.evaluate(() => window.hacked), undefined);
        assert.equal(await page.locator('#prompt-studio img, #prompt-studio script').count(), 0);
    }],
    ['without a clipboard and without storage everything else works', async ({browser}) => {
        const page = await openPage(browser);
        await page.addInitScript(() => {
            Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('denied'))}});
            document.execCommand = () => false;
            Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('denied', 'SecurityError'); }});
        });
        await refuseCookies(page);
        await studio(page);
        await fill(page, {task: 'Geht trotzdem.', context: 'Ja.'});
        await page.locator('[data-ps-copy]:visible').first().click();
        await says(page, 'Der Browser erlaubt kein Kopieren');
        assert((await page.evaluate(() => getSelection().toString())).includes('Geht trotzdem.'));
        await openFold(page, 'ps-files');
        assert(await page.isDisabled('#ps-store'));
        assert((await page.locator('#ps-files-body').innerText()).includes('erlaubt hier kein Speichern'));
        assert((await download(page, '#ps-save-md')).text.includes('Geht trotzdem.'));
        assert.deepEqual(page.problems, []);
        await page.context().close();
    }],
    ['leaving, the language and the areas never lose text silently', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Nicht verlieren.'});
        await page.locator('.ps-nav a', {hasText: 'Verbessern'}).click();
        await page.locator('.ps-nav a', {hasText: 'Erstellen'}).click();
        assert.equal(await page.inputValue('#ps-field-task'), 'Nicht verlieren.');
        await page.click('header .swap');
        assert.equal(await page.inputValue('#ps-field-task'), 'Nicht verlieren.');
        await switchLanguage(page, 'en');
        await answer(page, 'Hier bleiben');
        assert.equal(await page.inputValue('#ps-field-task'), 'Nicht verlieren.');
        assert.equal(await page.getAttribute('html', 'lang'), 'de');
        // Interface and prompt have languages of their own.
        await page.selectOption('#ps-prompt-language', 'en');
        await fill(page, {context: 'Bleibt deutsch.'});
        assert.match(await output(page), /## Task[\s\S]*Nicht verlieren\.[\s\S]*## Context[\s\S]*Bleibt deutsch\./);
        await switchLanguage(page, 'en');
        await answer(page, 'Auf diesem Gerät speichern und verlassen');
        await Promise.all([page.waitForURL('**/en/prompt-studio/**'), enterPassword(page)]);
        await page.click('#ps-resume-open');
        await enterPassword(page, false);
        await page.locator('.ps-stored button', {hasText: 'Open'}).first().click();
        await page.locator('[data-ps-output]', {hasText: 'Nicht verlieren.'}).waitFor();
        assert.equal(await page.inputValue('#ps-field-task'), 'Nicht verlieren.');
        assert.equal(await page.inputValue('#ps-prompt-language'), 'en');
        assert(!/[äöüß]|\bund\b/.test((await page.locator('#ps-editor-body').innerText()).replace('Nicht verlieren.', '')));
        await openFold(page, 'ps-files');
        await page.click('#ps-stored-clear');
        await answer(page, 'Delete all');
        // The later flows share this page and start with an empty storage.
        await page.waitForFunction(key => localStorage.getItem(key) === null, STORAGE_KEY);
    }],
    ['the finished text can be edited freely and the form comes back', async ({page}) => {
        await studio(page);
        await fill(page, {task: 'Aus dem Formular.', context: 'Kontext.'});
        await page.click('#ps-free-start');
        await page.fill('#ps-free', 'Ganz eigener Text');
        await settled(page);
        assert.equal(await copyPrompt(page), 'Ganz eigener Text');
        await page.click('#ps-free-leave');
        assert((await output(page)).includes('Aus dem Formular.'));
        assert.match(await page.locator('[data-ps-version-count]').innerText(), /1 Version/);
        assert.equal(await copied(page, '.ps-part .ps-icon-button'), (await page.locator('.ps-part pre').first().textContent()));
    }],
    ['everything is reached with the keyboard, and the focus stays where it belongs', async ({page}) => {
        await studio(page);
        await page.focus('#ps-profile');
        await page.keyboard.press('Tab');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'ps-prompt-language');
        await page.keyboard.press('Tab');
        await page.keyboard.type('Mit der Tastatur.');
        await settled(page);
        assert.equal(await page.evaluate(() => document.activeElement.id), 'ps-field-task');
        const go = page.locator('#ps-check-body button', {hasText: 'Zum Feld'}).first();
        await go.focus();
        await page.keyboard.press('Enter');
        assert.match(await page.evaluate(() => document.activeElement.id), /^ps-field-/);
        await page.focus('#ps-new');
        await page.keyboard.press('Enter');
        await page.waitForSelector('#ps-dialog[open]');
        assert(await page.evaluate(() => document.querySelector('#ps-dialog').contains(document.activeElement)));
        await page.keyboard.press('Escape');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'ps-new');
        assert.equal(await page.inputValue('#ps-field-task'), 'Mit der Tastatur.');
        await page.locator('.ps-switch input[value=basic]').focus();
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.isChecked('.ps-switch input[value=advanced]'), true);
        await page.focus('#ps-order > summary, #ps-blocks > summary');
        await page.keyboard.press('Enter');
    }],
    ['every control has a name, every id is unique and references lead somewhere', async ({page}) => {
        for (const address of ['/de/prompt-studio/', '/en/prompt-studio/#improve']) {
            await studio(page, address);
            if (address.endsWith('improve')) {
                await page.fill('#ps-paste', '# Task\nWrite about {{topic}}.');
                await page.click('#ps-paste-start');
            } else await fill(page, {task: 'Schreib über {{thema}}.'});
            await advanced(page);
            await page.click('#ps-version-save');
            await page.evaluate(() => document.querySelectorAll('#prompt-studio details').forEach(element => { element.open = true; }));
            await page.click('#ps-example-add');
            await page.click('#ps-section-add');
            await settled(page);
            assert.deepEqual(await page.evaluate(() => {
                const problems = [];
                const ids = [...document.querySelectorAll('[id]')].map(element => element.id);
                problems.push(...ids.filter((id, index) => ids.indexOf(id) !== index).map(id => `twice: ${id}`));
                document.querySelectorAll('#prompt-studio :is(button, input, select, textarea, a, [role=region], [role=group])').forEach(element => {
                    const name = element.getAttribute('aria-label') || element.textContent.trim()
                        || document.getElementById(element.getAttribute('aria-labelledby'))?.textContent;
                    const labelled = element.matches('input, select, textarea') ? element.labels.length || element.getAttribute('aria-label') : name;
                    if (!labelled) problems.push(`no name: ${element.outerHTML.slice(0, 120)}`);
                    for (const attribute of ['aria-describedby', 'aria-labelledby']) {
                        for (const id of (element.getAttribute(attribute) || '').split(/\s+/).filter(Boolean)) {
                            if (!document.getElementById(id)) problems.push(`${attribute} without target: ${id}`);
                        }
                    }
                });
                const levels = [...document.querySelectorAll('main :is(h1, h2, h3, h4)')].map(element => Number(element.tagName[1]));
                if (levels.filter(level => level === 1).length !== 1) problems.push('not one h1');
                levels.forEach((level, index) => { if (index && level > levels[index - 1] + 1) problems.push(`heading skips to h${level}`); });
                return problems;
            }), []);
        }
    }],
    ['on a phone one part is visible at a time and nothing gets lost', async ({phone}) => {
        await studio(phone);
        assert.equal(await phone.locator('[data-ps-count]').textContent(), '', 'findings before anything was written');
        await fill(phone, {task: 'Unterwegs geschrieben.'});
        assert.equal(await phone.locator('.ps-preview').isVisible(), false);
        await phone.tap('[data-ps-view=check]');
        assert(await phone.locator('.ps-review').isVisible());
        await phone.locator('#ps-check-body button', {hasText: 'Zum Feld'}).first().tap();
        assert(await phone.locator('.ps-editor').isVisible());
        await phone.tap('[data-ps-view=result]');
        assert((await output(phone)).includes('Unterwegs geschrieben.'));
        assert((await copyPrompt(phone)).includes('Unterwegs geschrieben.'));
        await phone.tap('[data-ps-view=edit]');
        assert.equal(await phone.inputValue('#ps-field-task'), 'Unterwegs geschrieben.');
        // Large enough for a finger, and no zoom when a field gets the focus.
        const small = await phone.locator('#prompt-studio button:visible').evaluateAll(all => all.map(element => [element.textContent.trim() || element.ariaLabel, element.getBoundingClientRect()])
            .filter(([, box]) => box.height < 40 || box.width < 40).map(([name, box]) => `${name} ${Math.round(box.width)}x${Math.round(box.height)}`));
        assert.deepEqual(small, []);
        assert(await phone.locator('#ps-field-task').evaluate(element => parseFloat(getComputedStyle(element).fontSize)) >= 16);
    }],
    ['long prompts and code fit at every width, in both themes and with large text', async ({page}) => {
        await studio(page);
        await page.selectOption('#ps-profile', 'code');
        await advanced(page);
        const code = `${'x'.repeat(400)}\n${'    if (a < b) { return "lang"; }\n'.repeat(400)}`;
        const material = page.locator('#ps-field-material');
        await fill(page, {task: 'Finde den Fehler.\n'.repeat(20)});
        await material.fill(code);
        await page.click('#ps-version-save');
        await page.evaluate(() => document.querySelectorAll('#prompt-studio details').forEach(element => { element.open = true; }));
        await settled(page);
        assert((await copyPrompt(page)).includes(code.trimEnd()));
        const problems = [];
        for (const theme of ['light', 'dark']) {
            await page.evaluate(name => document.documentElement.setAttribute('data-theme', `mentoroai-${name}`), theme);
            for (const width of WIDTHS) {
                await page.setViewportSize({width, height: 900});
                for (const view of width < 1024 ? ['edit', 'check', 'result'] : ['edit']) {
                    if (width < 1024) await page.click(`[data-ps-view=${view}]`);
                    if (await excess(page) > 0) problems.push(`${theme} ${width} ${view}: ${await excess(page)}`);
                }
            }
            for (const selector of ['.ps-level', '.ps-nav a', '[data-ps-copy]']) {
                const ratio = await contrast(page, `${selector}:visible`);
                if (ratio < 4.5) problems.push(`${theme} ${selector}: ${ratio.toFixed(1)}`);
            }
        }
        await page.addStyleTag({content: 'html { font-size: 200% !important; }'});
        for (const width of [320, 1024]) {
            await page.setViewportSize({width, height: 700});
            for (const view of ['edit', 'result']) {
                const button = page.locator(`[data-ps-view=${view}]`);
                if (await button.isVisible()) await button.click();
                if (await excess(page) > 0) problems.push(`200 % at ${width} ${view}: ${await excess(page)}`);
            }
        }
        await page.setViewportSize({width: 1280, height: 900});
        assert.deepEqual(problems, []);
    }],
    ['whoever wants less motion gets none', async ({browser}) => {
        const page = await openPage(browser, {reducedMotion: 'reduce'});
        await refuseCookies(page);
        await studio(page);
        await fill(page, {task: 'Ruhig.'});
        await page.click('#ps-version-save');
        const moving = await page.evaluate(() => document.getAnimations().filter(animation => {
            const {duration, iterations} = animation.effect.getComputedTiming();
            return duration > 10 || iterations === Infinity;
        }).length);
        assert.equal(moving, 0);
        await page.context().close();
    }],
    ['without JavaScript the library works and the editor says what is missing', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 800}});
        const page = await context.newPage();
        await page.goto(`${BASE}/de/prompt-studio/`);
        assert((await page.locator('main').innerText()).includes('brauchst du JavaScript'));
        assert.equal(await page.locator('#ps-loading').isVisible(), false);
        await follow(page, page.locator('.ps-nav a', {hasText: 'Vorlagen'}));
        await page.selectOption('main select[name=tool]', 'chatgpt');
        await Promise.all([page.waitForNavigation(), page.click('main form:has(select[name=tool]) button')]);
        assert.equal(new URL(page.url()).search, '?tool=chatgpt');
        await follow(page, page.locator('main .card-link').first());
        assert((await page.locator('main').innerText()).includes('Ersetze die Angaben'));
        await context.close();
    }],
    ['the account stores nothing before it is switched on, then everything a user wants', async ({browser, page}) => {
        // A visitor learns about it, nothing else changes.
        await studio(page);
        await openFold(page, 'ps-files');
        assert((await page.getAttribute('#ps-account-link', 'href')).startsWith('/accounts/login/'));
        const user = await accountUser(browser);
        const requests = [];
        user.on('request', request => { if (/\/prompt-studio\/account\//.test(request.url())) requests.push(`${request.method()} ${request.postData() ?? ''}`); });
        await studio(user);
        await fill(user, {task: SECRET});
        await openFold(user, 'ps-files');
        assert.equal(await user.locator('#ps-place-account').count(), 0);
        await store(user, {password: true});
        assert.deepEqual(requests, []);

        await Promise.all([user.waitForURL('**/de/account/dashboard/**'), user.click('#ps-account-link')]);
        await follow(user, user.locator('#prompt-storage button', {hasText: 'Speicherung in meinem Konto erlauben'}));
        assert((await user.locator('main, [role=alert]').allInnerTexts()).join().includes('0 Projekte'));
        await follow(user, user.locator('#prompt-storage a', {hasText: 'Prompt Studio öffnen'}));
        await user.waitForSelector('#ps-resume:not([hidden])');

        // What lies on this device moves, without a password for the account.
        await openFold(user, 'ps-files');
        await user.click('#ps-move');
        await enterPassword(user, false);
        await says(user, 'In dein Konto verschoben: 1.');
        assert.equal(await stored(user), null);
        await user.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await says(user, 'Projekt geöffnet');
        assert.equal(await user.inputValue('#ps-field-task'), SECRET);
        assert.equal(await user.isChecked('#ps-place-account'), true);
        await Promise.all([user.waitForResponse(response => response.request().method() === 'PUT' && response.ok()), fill(user, {task: `${SECRET} neu`})]);

        // Another device: signing in is enough.
        const other = await device(browser);
        await studio(other);
        await other.click('#ps-resume-open');
        await other.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await says(other, 'Projekt geöffnet');
        assert.equal(await other.inputValue('#ps-field-task'), `${SECRET} neu`);

        // Without a connection nothing is lost, and leaving asks.
        await connection(user, 'cut');
        await fill(user, {task: `${SECRET} ohne Netz`});
        await says(user, 'nicht erreichbar');
        await user.locator('header .brand').click();
        await answer(user, 'Hier bleiben');
        await connection(user, 'fine');
        await user.evaluate(() => window.dispatchEvent(new Event('online')));
        await says(user, 'wieder erreichbar');

        // An answer that got lost is no conflict with itself.
        await connection(user, 'answers lost');
        await fill(user, {task: `${SECRET} angekommen`});
        await says(user, 'nicht erreichbar');
        await connection(user, 'fine');
        await user.evaluate(() => window.dispatchEvent(new Event('online')));
        await says(user, 'wieder erreichbar');
        assert.equal(await user.isChecked('#ps-place-account'), true);

        // The other device shows the new state once somebody looks at it again.
        await other.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
        await says(other, 'den neuesten Stand');
        assert.equal(await other.inputValue('#ps-field-task'), `${SECRET} angekommen`);

        // With an older state it neither deletes nor overwrites a newer one.
        const saved = page => page.waitForResponse(response => response.request().method() === 'PUT' && response.ok());
        await Promise.all([saved(user), fill(user, {task: `${SECRET} neuer`})]);
        await other.click('#ps-place-none');
        await says(other, 'nicht gelöscht');
        assert.equal(await other.isChecked('#ps-place-none'), true);
        await other.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await answer(other, 'Ersetzen');
        await says(other, 'Projekt geöffnet');
        assert.equal(await other.inputValue('#ps-field-task'), `${SECRET} neuer`);
        await Promise.all([saved(user), fill(user, {task: `${SECRET} am neuesten`})]);
        await fill(other, {task: 'veraltet'});
        await says(other, 'auf einem anderen Gerät');
        assert.equal(await other.isChecked('#ps-place-none'), true);
        // Browsers report the refusal themselves.
        [user, other].forEach(device => { device.problems = device.problems.filter(text => !/409/.test(text)); });

        // Back to this device, and out of the account.
        // (This page still knows the password of the device.)
        await user.click('#ps-place-device');
        await user.waitForFunction(() => document.querySelector('#ps-place-device').checked);
        assert((await user.locator('#ps-files-body').innerText()).includes('In deinem Konto ist noch nichts gespeichert'));
        assert.deepEqual(user.problems, []);
        await user.context().close();
        await other.context().close();
    }],
    ['an extra password keeps the account from reading', async ({browser}) => {
        const user = await accountUser(browser, {enable: true});
        const bodies = [];
        await studio(user);
        await fill(user, {task: SECRET});
        await openFold(user, 'ps-files');
        await user.click('#ps-place-account');
        await says(user, 'In deinem Konto gespeichert');
        await user.click('#ps-protect');
        await enterPassword(user);
        await says(user, 'geschützt');
        user.on('request', request => { if (request.method() === 'PUT') bodies.push(request.postData()); });
        await Promise.all([user.waitForResponse(response => response.request().method() === 'PUT' && response.ok()), fill(user, {task: `${SECRET} neu`})]);
        assert(bodies.length && !bodies.join().includes(SECRET));

        const other = await device(browser);
        await studio(other);
        await other.click('#ps-resume-open');
        await other.waitForSelector('#ps-password');
        assert((await other.locator('#ps-dialog').innerText()).includes('nicht das deines Kontos'));
        await enterPassword(other, false);
        await other.locator('.ps-stored button', {hasText: 'Öffnen'}).click();
        await says(other, 'Projekt geöffnet');
        assert.equal(await other.inputValue('#ps-field-task'), `${SECRET} neu`);
        await other.click('#ps-unprotect');
        await answer(other, 'Passwort entfernen');
        await says(other, 'Das zusätzliche Passwort ist entfernt');
        await other.locator('.ps-stored button[aria-label*="löschen"]').click();
        await answer(other, 'Löschen');
        await says(other, 'Aus deinem Konto gelöscht');
        assert.equal(await other.isChecked('#ps-place-none'), true);

        // The page fits on a phone, also with everything open.
        await user.setViewportSize({width: 320, height: 800});
        assert(await excess(user) <= 0);
        assert.deepEqual([...user.problems, ...other.problems], []);
        await user.context().close();
        await other.context().close();
    }],
    ['templates are filtered by tool, and tool pages lead to them', async ({page}) => {
        await page.goto(`${BASE}/de/prompts/?tool=chatgpt`);
        const titles = await page.locator('main .card-link').allInnerTexts();
        assert(titles.length > 6 && new Set(titles).size === titles.length);
        const next = page.locator('main nav a[href*="page=2"]').first();
        assert((await next.getAttribute('href')).includes('tool=chatgpt'));
        await follow(page, next);
        assert.equal(await page.inputValue('main select[name=tool]'), 'chatgpt');
        await page.goto(`${BASE}/de/catalog/chatgpt/`);
        const section = page.locator('section', {has: page.locator('h2', {hasText: 'Passende Prompts'})});
        assert.equal(await section.locator('.card-link').count(), 6);
        await follow(page, section.locator('a', {hasText: 'Alle passenden Prompts anzeigen'}));
        assert.equal(page.url(), `${BASE}/de/prompts/?tool=chatgpt`);
    }],
    ['one entry in the menu, no comparisons, and old addresses say so', async ({page, phone}) => {
        for (const [visitor, menu] of [[page, 'header nav a:visible'], [phone, '#mobile-nav-menu a:visible']]) {
            await visitor.goto(`${BASE}/de/`);
            if (visitor === phone) await phone.click('#mobile-nav-trigger');
            const names = (await visitor.locator(menu).allInnerTexts()).map(name => name.trim());
            assert.equal(names.filter(name => name === 'Prompt Studio').length, 1, names.join());
            assert.deepEqual(names.filter(name => /^(Prompts|Vergleiche)$/.test(name)), []);
            assert(!/Vergleiche/.test(await visitor.locator('footer').innerText()));
            for (const address of [TEMPLATE, '/de/prompts/', '/de/prompt-studio/']) {
                await visitor.goto(BASE + address);
                assert.equal(await visitor.locator('header [aria-current]').first().textContent().then(text => text.trim()), 'Prompt Studio', address);
            }
        }
        for (const address of ['/de/compare/', '/en/compare/', '/de/compare/vier-schreibassistenten-im-test-de/']) {
            const response = await page.goto(BASE + address);
            assert.equal(response.status(), 410);
            assert.equal(await page.locator('main a[href*="/catalog/"], main a[href*="/prompt-studio/"]').count() > 0, true);
        }
        assert(!(await (await page.request.get(`${BASE}/sitemap.xml`)).text()).includes('/compare/'));
    }],
];

(async () => {
    const browser = await launch();
    const quiet = async options => {
        const page = await openPage(browser, options);
        await refuseCookies(page);
        // Answers "leave the page?" when a flow starts over.
        page.on('dialog', dialog => dialog.accept());
        return page;
    };
    const page = await quiet();
    const phone = await quiet({viewport: {width: 390, height: 844}, hasTouch: true});
    const wanted = process.argv[2];
    const chosen = wanted ? flows.filter(([name]) => name.includes(wanted)) : flows;
    watched.push(page, phone);
    const failed = await play(chosen, {browser, page, phone}, watched);
    await browser.close();
    process.exit(failed);
})();
