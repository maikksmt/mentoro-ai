// One story from the first draft to the published page and back, played by an
// author, an editor and visitors. Later steps build on earlier ones.
const assert = require('assert');
const {BASE, IMAGE, confirm, launch, play, richText, save, signIn, submitWith, typeRichText} = require('./browser');

const TITLE = '.studio-title-input';
const SECTION = '[data-row=section]';

const mainText = page => page.textContent('main');
const inEditor = (page, language = 'de') => page.goto(`${editorUrl}?content=${language}`);
let editorUrl, publicUrl, reviewUrl;

const flows = [
    ['a new guide with sections and a link', async ({author}) => {
        await author.goto(`${BASE}/de/studio/`);
        assert((await mainText(author)).includes('Neu hier?'));
        await author.goto(`${BASE}/de/studio/content/guides/new/`);
        await author.fill(TITLE, 'E2E Leitfaden');
        await typeRichText(author, 0, 'Die Einleitung.');
        await typeRichText(author, 1, 'Der Haupttext.');
        await author.locator('[data-add-row]').first().click();
        await author.locator(`${SECTION} input[name$="-title"]`).first().fill('Abschnitt A');
        await author.locator('form [data-add-row]').last().click();
        assert.equal(await author.locator(SECTION).count(), 2);
        await author.locator(SECTION).nth(1).locator('input[name$="-title"]').first().fill('Abschnitt B');
        await author.locator(SECTION).nth(1).locator('button[data-move=up]').first().press('Enter');
        assert.equal(await author.locator(`${SECTION} [data-row-title]`).first().textContent(), 'Abschnitt B');

        const first = author.locator(SECTION).first();
        await first.locator('[data-add-row]').click();
        await first.locator('[data-link-search] input').fill('Midj');
        await first.locator('[role=option]').first().waitFor();
        await author.keyboard.press('ArrowDown');
        await author.keyboard.press('Enter');
        assert((await first.locator('[data-link-label]').textContent()).includes('Midjourney'));
        assert((await author.textContent('[data-save-state]')).includes('Nicht gespeichert'));
        await save(author);
        assert.match(author.url(), /guides\/\d+/);
        editorUrl = author.url().split('?')[0];
    }],
    ['everything is there after reopening', async ({author}) => {
        await author.goto(editorUrl);
        assert.equal(await author.inputValue(TITLE), 'E2E Leitfaden');
        assert.equal(await author.locator(`${SECTION} [data-row-title]`).first().textContent(), 'Abschnitt B');
        assert((await author.locator('textarea[data-richtext]').nth(1).inputValue()).includes('Der Haupttext.'));
    }],
    ['the text editor speaks German and says "du"', async ({author}) => {
        await richText(author, 1);
        const [bold, words, help] = await author.evaluate(() =>
            ['Bold', '{0} words', 'Rich Text Area. Press ALT-0 for help.'].map(text => tinymce.i18n.translate(text)));
        assert.equal(bold, 'Fett');
        assert.equal(words, '{0} Wörter');
        assert(help.includes('Drücke Alt+0'), help);
    }],
    ['the interface language is switched and the text stays in its own', async ({author}) => {
        await richText(author, 1);
        const state = () => author.evaluate(() => [
            location.pathname.split('/')[1], document.documentElement.lang,
            document.querySelector('form[action*="setlang"] [aria-current]').value,
        ]);
        const title = await author.inputValue('[data-title-field], input[name$="title"]');
        for (const language of ['en', 'de']) {
            await Promise.all([
                author.waitForURL(url => url.pathname.startsWith(`/${language}/studio/`)),
                author.click(`form[action*="setlang"] [value="${language}"]`),
            ]);
            assert.deepEqual(await state(), [language, language, language]);
            assert.equal(await author.inputValue('[data-title-field], input[name$="title"]'), title);
        }
    }],
    ['the text editor keeps the page heading out and looks like the site', async ({author}) => {
        const id = await richText(author, 1);
        const result = await author.evaluate(name => {
            const editor = tinymce.get(name);
            const before = editor.getContent();
            editor.setContent('<h1>Eins</h1><h2>Zwei</h2>');
            const content = editor.getContent();
            editor.setContent(before);
            return {content, classes: editor.getBody().className, plugins: Object.keys(editor.plugins)};
        }, id);
        assert(!result.content.includes('<h1'));
        assert(result.content.includes('<h2>Zwei</h2>'));
        assert(result.classes.includes('reading-column'));
        for (const plugin of ['preview', 'visualchars', 'quickbars', 'table']) assert(result.plugins.includes(plugin), plugin);
    }],
    ['the text uses the whole field, the preview the width of the site', async ({author}) => {
        const id = await richText(author, 1);
        const field = await author.evaluate(name => {
            const editor = tinymce.get(name);
            editor.focus();
            const {left, right} = editor.getBody().getBoundingClientRect();
            const view = editor.getWin();
            return {left, right: view.document.documentElement.clientWidth - right, outline: view.getComputedStyle(editor.getBody()).outlineStyle};
        }, id);
        assert.deepEqual(field, {left: 16, right: 16, outline: 'none'});
        await author.evaluate(name => tinymce.get(name).execCommand('mcePreview'), id);
        const body = author.frameLocator('.tox-dialog iframe').locator('body.reading-column');
        await body.waitFor();
        assert.notEqual(await body.evaluate(element => getComputedStyle(element).maxWidth), 'none');
        await author.keyboard.press('Escape');
        await author.waitForSelector('.tox-dialog', {state: 'detached'});
    }],
    ['an image goes into the text', async ({author}) => {
        await author.goto(editorUrl);
        const id = await typeRichText(author, 1, ' ');
        await author.evaluate(name => tinymce.get(name).execCommand('mceImage'), id);
        await author.locator('.tox-dialog .tox-browse-url').click();
        await author.waitForSelector('#image-dialog[open] [data-picker-upload]');
        await author.locator('#image-dialog input[type=file]').setInputFiles({name: 'pic.png', mimeType: 'image/png', buffer: IMAGE});
        await author.locator('[data-picker-upload] button').click();
        await author.waitForSelector('#image-dialog:not([open])', {state: 'attached'});
        await author.waitForFunction(() => /\.png/.test(document.querySelector('.tox-dialog .tox-textfield').value));
        await author.locator('.tox-dialog .tox-textfield').nth(1).fill('Ein Testbild');
        await author.locator('.tox-dialog__footer button').last().click();
        await save(author);
        assert.match(await author.locator('textarea[data-richtext]').nth(1).inputValue(), /<img[^>]+alt="Ein Testbild"/);
    }],
    ['a second language leaves the first alone', async ({author}) => {
        await author.click('.studio-tabs a:has-text("Englisch")');
        await author.waitForURL(/content=en/);
        await author.fill(TITLE, 'E2E guide');
        await typeRichText(author, 0, 'Intro.');
        await typeRichText(author, 1, 'Body text.');
        await save(author);
        assert(author.url().includes('content=en'));
        await inEditor(author);
        assert.equal(await author.inputValue(TITLE), 'E2E Leitfaden');
    }],
    ['leaving with unsaved changes asks first', async ({author}) => {
        await author.fill(TITLE, 'x');
        let asked = false;
        author.once('dialog', dialog => { asked = true; dialog.accept(); });
        await author.goto(`${BASE}/de/studio/`);
        assert(asked);
    }],
    ['the preview shows the draft with its image', async ({author}) => {
        await author.goto(`${editorUrl}preview/de/`);
        assert((await author.textContent('body')).includes('Vorschau'));
        const image = author.locator('img[alt="Ein Testbild"]');
        await image.scrollIntoViewIfNeeded();
        await author.waitForFunction(() => document.querySelector('img[alt="Ein Testbild"]').naturalWidth > 0);
    }],
    ['review, feedback, second attempt, approval', async ({author, editor}) => {
        await inEditor(author);
        await author.click('button[data-confirm*="Prüfung einreichen"]');
        await confirm(author);
        assert((await mainText(author)).includes('Zur Prüfung eingereicht'));

        await editor.goto(`${BASE}/de/studio/reviews/`);
        await editor.click('text=E2E Leitfaden');
        await editor.waitForURL(/reviews\/guides/);
        reviewUrl = editor.url();
        assert((await mainText(editor)).includes('Abschnitt B'));
        await decide(editor, 'Änderungen anfordern', 'Bitte kürzen.');

        await author.goto(`${BASE}/de/studio/`);
        assert((await mainText(author)).includes('Bitte kürzen.'));
        await inEditor(author);
        assert((await mainText(author)).includes('Bitte kürzen.'));
        await author.fill(TITLE, 'E2E Leitfaden kurz');
        await save(author);
        await author.click('button[data-confirm*="Prüfung einreichen"]');
        await confirm(author);
        await decide(editor, 'Freigeben');
    }],
    ['a date for the publication is set, survives and is removed', async ({author}) => {
        await inEditor(author);
        await author.click('#planned-date summary');
        await author.fill('#publish-at', '2099-01-02T09:30');
        assert(!(await author.textContent('[data-save-state]')).includes('Nicht gespeichert'));
        await submitWith(author, '#planned-date button:has-text("Veröffentlichung planen")');
        assert((await mainText(author)).includes('geht am 02.01.2099 09:30 von selbst online'));
        assert.equal(await author.inputValue('#publish-at'), '2099-01-02T09:30');
        await submitWith(author, '#planned-date button:has-text("Termin entfernen")');
        assert.equal(await author.locator('#planned-date[open]').count(), 0);
    }],
    ['publishing puts it on the site', async ({author, visitor}) => {
        await inEditor(author);
        await author.click('button[data-confirm*="veröffentlichen"]');
        await confirm(author);
        assert((await mainText(author)).includes('ist jetzt online'));
        await author.goto(`${editorUrl}public/de/`);
        publicUrl = author.url();
        await visitor.goto(publicUrl);
        assert((await visitor.textContent('h1')).includes('E2E Leitfaden kurz'));
    }],
    ['the next draft stays invisible to visitors', async ({author, visitor}) => {
        await inEditor(author);
        await author.fill(TITLE, 'GEHEIMER ENTWURF');
        await save(author);
        for (const url of [publicUrl, `${BASE}/de/guides/`, `${BASE}/de/`, `${BASE}/de/search/?q=GEHEIMER`]) {
            await visitor.goto(url);
            const page = (await visitor.content()).replaceAll('q=GEHEIMER', '').replaceAll('"GEHEIMER"', '');
            assert(!page.includes('GEHEIMER ENTWURF'), url);
        }
    }],
    ['an earlier version comes back as a draft', async ({author}) => {
        await author.goto(`${editorUrl}history/`);
        await author.locator('.studio-row-title').nth(1).click();
        await author.waitForURL(/history\/\d+/);
        await author.click('button[data-confirm*="wiederherstellen"]');
        await confirm(author);
        await inEditor(author);
        assert.equal(await author.inputValue(TITLE), 'E2E Leitfaden kurz');
    }],
    ['two tabs do not overwrite each other', async ({author}) => {
        const second = await author.context().newPage();
        await second.goto(`${editorUrl}?content=de`);
        await author.fill(TITLE, 'Tab eins');
        await save(author);
        await second.fill(TITLE, 'Tab zwei');
        await save(second);
        assert((await mainText(second)).includes('inzwischen geändert'));
        assert.equal(await second.inputValue(TITLE), 'Tab zwei');
        await inEditor(author);
        assert.equal(await author.inputValue(TITLE), 'Tab eins');
    }],
    ['a prepared entry is checked first and then saved with both languages', async ({author}) => {
        const entry = {
            format: 'mentoroai-studio-entry', version: 1, type: 'prompt', tags: ['Importprobe'],
            de: {title: 'E2E Import', slug: 'e2e-import-de', intro: '<p>Kurz.</p>', body: '<p>Frage</p>'},
            en: {title: 'E2E import', slug: 'e2e import', intro: '<p>Short.</p>', body: '<p>Question</p>'},
        };
        const check = async () => {
            await author.setInputFiles('[name=file]', {name: 'entry.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(entry))});
            await author.focus('button[value=check]');
            await Promise.all([author.waitForNavigation(), author.keyboard.press('Enter')]);
        };
        await author.goto(`${BASE}/de/studio/content/new/`);
        await Promise.all([author.waitForNavigation(), author.click('a[href$="/content/import/"]')]);
        await check();
        assert((await author.textContent('[role=alert]')).includes('Englisch · Webadresse'));
        // The browser reports the refused page itself as a problem.
        author.problems.splice(0);
        entry.en.slug = 'e2e-import-en';
        await check();
        assert.equal(await author.locator('[data-import-result=created]').count(), 1);
        await Promise.all([author.waitForNavigation(), author.click('button[value=draft]')]);
        assert.equal(await author.inputValue(TITLE), 'E2E Import');
        assert((await mainText(author)).includes('Beide Sprachen sind als Entwurf gespeichert.'));
        const file = await (await author.request.get(`${author.url().split('?')[0]}export/`)).json();
        assert.deepEqual([file.en.title, file.tags], ['E2E import', ['Importprobe']]);
    }],
    ['others stay outside', async ({browser, editor, visitor}) => {
        const reader = await signIn(browser, 'normal');
        assert.equal((await reader.goto(editorUrl)).status(), 403);
        assert.equal((await editor.goto(editorUrl)).status(), 404);
        assert((await editor.goto(`${BASE}/admin/`)).url().includes('login'));
        assert((await visitor.goto(editorUrl)).url().includes('login'));
    }],
];

async function decide(editor, button, note) {
    await editor.goto(reviewUrl);
    if (note) await editor.fill('textarea[name=note]', note);
    await editor.click(`button:has-text("${button}")`);
    await editor.waitForURL(url => url.href !== reviewUrl);
}

(async () => {
    const browser = await launch();
    const people = {
        browser, author: await signIn(browser, 'neu'), editor: await signIn(browser, 'editor'),
        visitor: await (await browser.newContext()).newPage(),
    };
    const failed = await play(flows, people, [people.author]);
    await browser.close();
    process.exit(failed);
})();
