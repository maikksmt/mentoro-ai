// The glossary: looking something up, and writing an explanation in the Studio.
const assert = require('assert');
const fs = require('fs');
const {BASE, TAB, contrast, insertBlueprint, launch, openPage, play, refuseCookies, richText, save, signIn} = require('./browser');

const LIST = `${BASE}/de/glossary/`;
const WIDTHS = [320, 375, 768, 1024, 1440];
const TERMS = '#glossary-results .term-list li > a';
const HTMX = fs.readFileSync(require.resolve('../node_modules/htmx.org/dist/htmx.min.js'));

const names = page => page.locator(TERMS).allTextContents().then(all => all.map(text => text.trim()));
const status = page => page.textContent('#glossary-status').then(text => text.replace(/\s+/g, ' ').trim());
const follow = (page, link) => Promise.all([page.waitForNavigation(), link.click()]);
const query = page => new URL(page.url()).search;
const first = (page, name) => page.waitForFunction(
    ([selector, text]) => document.querySelector(selector)?.textContent.trim() === text, [TERMS, name]);
const overflow = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

// The requests htmx sends while `action` runs, and a moment longer.
async function updates(page, action) {
    const sent = [];
    const note = request => { if (request.headers()['hx-request']) sent.push(request.url()); };
    page.on('request', note);
    await action();
    await page.waitForTimeout(600);
    page.off('request', note);
    return sent;
}

async function openTerm(admin, name) {
    await admin.goto(`${BASE}/de/studio/glossary/?q=${encodeURIComponent(name)}`);
    await follow(admin, admin.locator(`a.studio-row-title:has-text("${name}")`).first());
    return richText(admin, 0);
}

const content = (page, id) => page.evaluate(name => tinymce.get(name).getContent(), id);
const dirty = page => page.evaluate(() => studioIsDirty());

const flows = [
    ['results follow the typing, with one request and one list', async ({reader}) => {
        await reader.goto(LIST);
        const sent = await updates(reader, () => reader.locator('#glossary-search').pressSequentially('kontext', {delay: 40}));
        assert.equal(sent.length, 1, sent.join('\n'));
        assert.deepEqual(await names(reader), ['Kontextfenster']);
        assert.equal(await reader.locator('.term-list').count(), 1);
        assert.match(await status(reader), /1 Begriff für „kontext“/);
        assert.equal(query(reader), '?q=kontext');
        assert.equal(await reader.evaluate(() => document.activeElement.id), 'glossary-search');
    }],
    ['a slow answer never replaces a newer one', async ({reader}) => {
        await reader.goto(LIST);
        const slow = async route => { await new Promise(done => setTimeout(done, 1200)); await route.continue().catch(() => {}); };
        await reader.route(/q=token/, slow);
        await reader.fill('#glossary-search', 'token');
        await reader.waitForRequest(/q=token/);
        await reader.fill('#glossary-search', 'agent');
        await first(reader, 'Agent');
        await reader.waitForTimeout(1300);
        assert.equal((await names(reader))[0], 'Agent');
        assert.equal(query(reader), '?q=agent');
        await reader.unroute(/q=token/, slow);
    }],
    ['a term is opened, and the way back leads to the same results', async ({reader}) => {
        await reader.goto(LIST);
        await reader.fill('#glossary-search', 'token');
        await first(reader, 'Token');
        await follow(reader, reader.locator(TERMS).first());
        assert.equal((await reader.textContent('h1')).trim(), 'Token');
        await reader.goBack();
        await first(reader, 'Token');
        assert.equal(await reader.inputValue('#glossary-search'), 'token');
        await follow(reader, reader.locator(TERMS).first());
        await follow(reader, reader.locator('a:has-text("Zurück zum Glossar")'));
        assert.equal(query(reader), '?q=token');
    }],
    ['topic, letter and search work together and are undone at once', async ({reader}) => {
        await reader.goto(LIST);
        const all = (await names(reader)).length;
        await reader.selectOption('#glossary-topic', 'technik');
        await first(reader, 'Embedding');
        const technology = await names(reader);
        assert(technology.length < all);
        await follow(reader, reader.locator('.letter-nav a:text-is("T")'));
        assert.deepEqual(await names(reader), ['Temperatur']);
        assert.equal(query(reader), '?category=technik&letter=T');
        assert.equal(await reader.locator('.letter-nav [aria-current]').textContent(), 'T');
        assert.equal(await reader.inputValue('#glossary-topic'), 'technik');
        await follow(reader, reader.locator('#glossary-status a'));
        assert.equal((await names(reader)).length, all);
        assert.equal(query(reader), '');
    }],
    ['nothing found leads on, and an empty field shows everything again', async ({reader}) => {
        await reader.goto(LIST);
        const all = (await names(reader)).length;
        await reader.fill('#glossary-search', 'Quastenflosser');
        await reader.waitForSelector('#glossary-results .empty-state');
        assert.match(await status(reader), /0 Begriffe/);
        assert.match(await reader.locator('.empty-state a').getAttribute('href'), /\/de\/search\/\?q=Quastenflosser/);
        await reader.fill('#glossary-search', '');
        await reader.waitForFunction(([selector, count]) => document.querySelectorAll(selector).length === count, [TERMS, all]);
        assert.equal(query(reader), '');
    }],
    ['everything can be reached and seen with the keyboard', async ({reader}) => {
        await reader.goto(LIST);
        await reader.focus('#glossary-search');
        const seen = [];
        for (let i = 0; i < 6; i += 1) {
            await reader.keyboard.press(TAB);
            seen.push(await reader.evaluate(() => {
                const style = getComputedStyle(document.activeElement);
                return [document.activeElement.id || document.activeElement.textContent.trim(), style.outlineStyle !== 'none' || style.boxShadow !== 'none'];
            }));
        }
        assert.deepEqual(seen.map(([name]) => name).slice(0, 4), ['glossary-topic', 'Suche', 'Alle', 'A']);
        assert(seen.every(([, visible]) => visible), JSON.stringify(seen));
    }],
    ['search and filters without JavaScript', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, viewport: {width: 375, height: 800}});
        const page = await context.newPage();
        await page.goto(LIST);
        await page.fill('#glossary-search', 'token');
        await page.selectOption('#glossary-topic', 'grundlagen');
        await follow(page, page.locator('.glossary-search button'));
        assert.equal((await names(page))[0], 'Token');
        assert.equal(await page.inputValue('#glossary-topic'), 'grundlagen');
        await context.close();
    }],
    ['an older explanation opens unchanged and stays as it was', async ({admin, reader}) => {
        const id = await openTerm(admin, 'Halluzination');
        assert.equal(await admin.locator('.tox-tinymce').count(), 1, 'the short definition has no editor');
        assert.match(await content(admin, id), /^<p><strong>Halluzinationen<\/strong> klingen .*<\/p>\s*<ul>\s*<li>/);
        assert.equal(await dirty(admin), false);
        await admin.fill('[name$=short_definition]', 'Erfundene Aussage eines KI-Modells.');
        await save(admin);
        await reader.goto(`${LIST}halluzination/`);
        assert.equal(await reader.locator('.detail-body p').count(), 1);
        assert.equal(await reader.locator('.detail-body li').textContent(), 'Prüfe Angaben.');
        assert((await reader.textContent('main')).includes('eines KI-Modells'));
    }],
    ['an explanation is written, undone, saved with the keyboard and online', async ({admin, reader}) => {
        const id = await openTerm(admin, 'Halluzination');
        const body = admin.frameLocator(`#${id}_ifr`).locator('body');
        const field = await admin.locator('[data-field=long_definition]').boundingBox();
        const editor = await admin.locator('.tox-tinymce').boundingBox();
        assert(Math.abs(field.width - editor.width) < 2 && editor.height >= 350, JSON.stringify([field, editor]));
        await body.click();
        await admin.keyboard.press('ControlOrMeta+End');
        await admin.keyboard.press('Enter');
        await admin.keyboard.press('Enter');
        await admin.keyboard.type('Übung macht den Meister.');
        assert.equal(await dirty(admin), true);
        await admin.evaluate(name => { tinymce.get(name).undoManager.add(); tinymce.get(name).execCommand('SelectAll'); tinymce.get(name).execCommand('Bold'); }, id);
        const bold = await content(admin, id);
        await admin.evaluate(name => tinymce.get(name).undoManager.undo(), id);
        assert.notEqual(await content(admin, id), bold);
        await admin.evaluate(name => tinymce.get(name).undoManager.redo(), id);
        assert.equal(await content(admin, id), bold);
        await admin.evaluate(name => tinymce.get(name).undoManager.undo(), id);
        await body.press('ControlOrMeta+End');
        // WebKit presents itself as a Mac, where TinyMCE listens to the command key.
        const key = await admin.evaluate(() => tinymce.Env.os.isMacOS()) ? 'Meta' : 'Control';
        await Promise.all([admin.waitForNavigation(), admin.keyboard.press(`${key}+s`)]);
        await richText(admin, 0);
        assert.equal(await dirty(admin), false);
        await reader.goto(`${LIST}halluzination/`);
        assert((await reader.textContent('.detail-body')).includes('Übung macht den Meister.'));
        await reader.goto(`${LIST}?q=${encodeURIComponent('Übung')}`);
        assert.deepEqual(await names(reader), ['Halluzination']);
    }],
    ['an example from a blueprint does not go online', async ({admin}) => {
        const id = await openTerm(admin, 'Temperatur');
        await admin.frameLocator(`#${id}_ifr`).locator('body').click();
        await insertBlueprint(admin, id, 'infobox_tip');
        await save(admin);
        assert.match(await admin.textContent('[data-field=long_definition] [data-field-error]'), /Blaupause/);
    }],
    ['the editor speaks English and follows the colours', async ({admin}) => {
        const id = await openTerm(admin, 'Temperatur');
        const english = admin.url().replace('/de/studio/', '/en/studio/');
        await admin.goto(english);
        await richText(admin, 0);
        assert.equal((await admin.locator('button[data-mce-name=blueprint]').textContent()).trim(), 'Insert blueprint');
        await admin.evaluate(() => localStorage.setItem('mentoroai-theme', 'mentoroai-dark'));
        await admin.reload();
        await richText(admin, 0);
        const theme = await admin.evaluate(name => tinymce.get(name).getDoc().documentElement.dataset.theme, id);
        assert.equal(theme, 'mentoroai-dark');
        await admin.evaluate(() => localStorage.setItem('mentoroai-theme', 'mentoroai-light'));
    }],
    ['five widths, large text and contrast in both themes', async ({reader, admin}) => {
        const wide = [];
        await openTerm(admin, 'Temperatur');
        for (const [page, urls] of [[reader, [LIST, `${LIST}?q=token`, `${LIST}?q=Quastenflosser`, `${LIST}token/`]], [admin, [admin.url()]]]) {
            for (const url of urls) {
                await page.goto(url);
                for (const width of WIDTHS) {
                    await page.setViewportSize({width, height: 900});
                    if (await overflow(page) > 0) wide.push(`${url} at ${width}`);
                }
                await page.setViewportSize({width: 320, height: 640});
                await page.addStyleTag({content: 'html { font-size: 200% !important; }'});
                if (await overflow(page) > 0) wide.push(`${url} at 320 with large text`);
            }
            await page.setViewportSize({width: 1280, height: 900});
        }
        assert.deepEqual(wide, []);
        for (const theme of ['light', 'dark']) {
            await reader.goto(`${LIST}?q=token`);
            await reader.evaluate(name => { document.documentElement.dataset.theme = `mentoroai-${name}`; }, theme);
            for (const selector of [TERMS, `${TERMS} mark`, '.term-list p', '.letter-nav a:not([aria-current])', '.letter-nav [aria-current]', '#glossary-status']) {
                assert(await contrast(reader, selector) >= 4.5, `${selector}, ${theme}`);
            }
        }
    }],
];

(async () => {
    const browser = await launch();
    const reader = await openPage(browser);
    // The version of package.json, also where the network does not lead to the CDN.
    await reader.route(/\/htmx\.org@/, route => route.fulfill({
        contentType: 'text/javascript', headers: {'access-control-allow-origin': '*'}, body: HTMX,
    }));
    await refuseCookies(reader);
    const admin = await signIn(browser, 'super');
    admin.on('dialog', dialog => dialog.accept().catch(() => {}));
    const failed = await play(flows, {browser, reader, admin}, [reader]);
    await browser.close();
    process.exit(failed);
})();
