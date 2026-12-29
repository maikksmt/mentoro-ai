// Working on long texts and translations, and the reference data an
// administrator looks after.
const assert = require('assert');
const {BASE, launch, play, richText, save, signIn} = require('./browser');

const TITLE = '.studio-title-input';
const SECTION = '[data-row=section]';
const WIDTHS = [320, 390, 768, 1024, 1440, 1920];

// The script folds the rows once the page is there.
const ready = page => page.waitForSelector('[data-toggle-all=section]:not([hidden])');
const folded = page => page.locator(`${SECTION}.is-folded`).count();
const overflow = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
let guideUrl, toolUrl;

const flows = [
    ['a long guide opens as a list of its sections', async ({admin}) => {
        await admin.goto(`${BASE}/de/studio/content/guides/?scope=all`);
        await admin.click('a.studio-row-title:has-text("KI verstehen und nutzen")');
        await admin.waitForSelector(TITLE);
        guideUrl = admin.url().split('?')[0];
        await ready(admin);
        const count = await admin.locator(SECTION).count();
        assert(count >= 4);
        assert.equal(await folded(admin), count);
        const toggle = admin.locator(`${SECTION} [data-toggle-row]`).nth(1);
        await toggle.focus();
        await admin.keyboard.press('Enter');
        assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
        assert.equal(await folded(admin), count - 1);
    }],
    ['what was open is open again, and nothing else', async ({admin}) => {
        await admin.reload();
        await ready(admin);
        assert.equal(await folded(admin), await admin.locator(SECTION).count() - 1);
        assert(!await admin.locator(SECTION).nth(1).evaluate(row => row.classList.contains('is-folded')));
    }],
    ['folded sections are moved, opened together, and saved with their texts', async ({admin}) => {
        const titles = () => admin.locator(`${SECTION} > .studio-rowcard-head [data-row-title]`).allTextContents();
        const before = await titles();
        await admin.locator(`${SECTION} > .studio-rowcard-head [data-move=down]`).nth(3).press('Enter');
        const moved = await titles();
        assert.deepEqual([moved[3], moved[4]], [before[4], before[3]]);
        await admin.click('[data-toggle-all=section]');
        assert.equal(await folded(admin), 0);
        await admin.click('[data-toggle-all=section]');
        assert.equal(await folded(admin), before.length);
        await save(admin);
        await ready(admin);
        const after = await titles();
        assert.deepEqual(after, moved, 'the new order was saved');
        await admin.click('[data-toggle-all=section]');
        const id = await richText(admin, 4);
        assert((await admin.evaluate(name => tinymce.get(name).getContent({format: 'text'}), id)).trim());
        await admin.click('[data-toggle-all=section]');
    }],
    ['a problem in a folded section opens it', async ({admin}) => {
        await admin.evaluate(selector => {
            document.querySelectorAll(selector)[2].querySelector('input[name$="-title"]').value = '';
        }, SECTION);
        await save(admin);
        assert(!await admin.locator(SECTION).nth(2).evaluate(row => row.classList.contains('is-folded')));
        assert(await admin.locator(SECTION).nth(2).locator('[data-field-error]').first().isVisible());
        // The answer to a refused form is a 422, which browsers report.
        admin.problems = admin.problems.filter(problem => !problem.includes('422'));
        await admin.goto(guideUrl);
    }],
    ['the original stays beside the translation', async ({admin}) => {
        await admin.setViewportSize({width: 1440, height: 900});
        await admin.goto(`${guideUrl}?content=en`);
        await admin.click('.studio-reference > summary');
        const side = await admin.evaluate(() => {
            const box = selector => document.querySelector(selector).getBoundingClientRect();
            return {text: box('.studio-editor-main'), reference: box('.studio-reference')};
        });
        assert(side.reference.left >= side.text.right, 'beside, not below');
        assert.equal(await admin.getAttribute('.studio-reference-body', 'lang'), 'de');
        await admin.reload();
        assert(await admin.locator('.studio-reference').evaluate(details => details.open), 'open again after loading');
        for (const width of WIDTHS) {
            await admin.setViewportSize({width, height: 900});
            assert(await overflow(admin) <= 0, `${width} pixels`);
        }
        await admin.click('.studio-reference > summary');
        await admin.setViewportSize({width: 1280, height: 900});
    }],
    ['the page stays still while the text editors start', async ({admin}) => {
        await admin.addInitScript(() => {
            window.shift = 0;
            if (!PerformanceObserver.supportedEntryTypes.includes('layout-shift')) return;
            new PerformanceObserver(list => list.getEntries().forEach(entry => {
                if (!entry.hadRecentInput) window.shift += entry.value;
            })).observe({type: 'layout-shift', buffered: true});
        });
        await admin.goto(`${BASE}/de/studio/content/guides/new/`);
        await richText(admin, 1);
        await admin.waitForTimeout(400);
        const shift = await admin.evaluate(() => window.shift);
        assert(shift < 0.1, `layout shift ${shift}`);
    }],
    ['an administrator adds a plan to a tool', async ({admin, visitor}) => {
        await admin.goto(`${BASE}/de/studio/tools/`);
        await admin.click('a.studio-row-title:has-text("Midjourney")');
        await admin.waitForSelector('[data-add-row=tier]');
        toolUrl = admin.url().split('?')[0];
        const tiers = await admin.locator('form [data-row=tier]').count();
        await admin.click('[data-add-row=tier]');
        const tier = admin.locator('form [data-row=tier]').last();
        await tier.locator('input[name$="-name"]').fill('E2E Tarif');
        await admin.fill(TITLE, 'Midjourney E2E');
        await save(admin);
        await admin.goto(toolUrl);
        assert.equal(await admin.locator('form [data-row=tier]').count(), tiers + 1);
        await visitor.goto(`${BASE}/de/catalog/?q=Midjourney`);
        assert((await visitor.textContent('.tool-card')).includes('Midjourney E2E'));
    }],
    ['a category and a tag are created and removed', async ({admin}) => {
        for (const kind of ['categories', 'tags']) {
            await admin.goto(`${BASE}/de/studio/${kind}/new/`);
            await admin.fill('form input[name$="name"]', 'E2E Eintrag');
            await save(admin);
            await admin.goto(`${BASE}/de/studio/${kind}/?q=E2E`);
            await admin.click('a.studio-row-title:has-text("E2E Eintrag")');
            await admin.click('a[href$="/delete/"]');
            await Promise.all([admin.waitForNavigation(), admin.click('main form button[type=submit], main form button.btn-error')]);
            await admin.goto(`${BASE}/de/studio/${kind}/?q=E2E`);
            assert.equal(await admin.locator('a.studio-row-title').count(), 0, kind);
        }
    }],
    ['every kind of page fits every screen', async ({admin}) => {
        const wide = [];
        const pages = ['', 'content/?scope=all', 'content/new/', 'content/import/', 'reviews/', 'media/', 'tools/', 'glossary/', 'categories/', 'help/'];
        for (const url of [...pages.map(page => `${BASE}/de/studio/${page}`), guideUrl, `${guideUrl}history/`, toolUrl]) {
            await admin.goto(url);
            for (const width of WIDTHS) {
                await admin.setViewportSize({width, height: 900});
                if (await overflow(admin) > 0) wide.push(`${url} at ${width}`);
            }
            // Text twice as large on the smallest screen.
            await admin.setViewportSize({width: 320, height: 640});
            await admin.addStyleTag({content: 'html { font-size: 200% !important; }'});
            if (await overflow(admin) > 0) wide.push(`${url} at 320 with large text`);
        }
        assert.deepEqual(wide, []);
    }],
];

(async () => {
    const browser = await launch();
    const admin = await signIn(browser, 'super');
    // Pages with unsaved text are left on purpose.
    admin.on('dialog', dialog => dialog.accept().catch(() => {}));
    const visitor = await (await browser.newContext()).newPage();
    const failed = await play(flows, {admin, visitor}, [admin]);
    await browser.close();
    process.exit(failed);
})();
