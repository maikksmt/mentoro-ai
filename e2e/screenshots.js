// Pictures of the pages that matter for a review of the design. They show the
// demo data; run.sh sets it up freshly each time.
//   e2e/run.sh screenshots <folder>
const fs = require('fs');
const path = require('path');
const {BASE, chromium, confirm, richText, save, signIn} = require('./browser');

const folder = process.argv[2];
fs.mkdirSync(folder, {recursive: true});

const DESKTOP = {width: 1280, height: 900}, PHONE = {width: 390, height: 844};
const studio = address => `${BASE}/de/studio/${address}`;

(async () => {
    const browser = await chromium.launch();

    async function open(name, viewport = DESKTOP, theme = 'light') {
        const page = await signIn(browser, name, {viewport, deviceScaleFactor: 2});
        await page.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
        page.on('dialog', dialog => dialog.accept());
        return page;
    }
    async function visit(page, address) {
        await page.goto(studio(address), {waitUntil: 'load'});
        await page.evaluate(() => document.fonts.ready);
    }
    async function shoot(page, name, fullPage = false) {
        await page.waitForTimeout(700);
        await page.screenshot({path: path.join(folder, `${name}.png`), fullPage});
    }
    // Text editors start when they come near the viewport.
    async function wholePage(page, name) {
        const count = await page.locator('textarea[data-richtext]:visible').count();
        for (let index = 0; index < count; index++) await richText(page, index);
        await page.evaluate(() => scrollTo(0, 0));
        await shoot(page, name, true);
    }
    // The address of a page of the author, found by its title.
    async function find(page, title) {
        await visit(page, `content/?q=${encodeURIComponent(title)}`);
        const link = await page.locator('.studio-list .studio-row-title').first().getAttribute('href');
        return link.split('/studio/')[1].split('?')[0];
    }

    const shots = {
        async newcomer() {
            await Promise.all([['desktop', DESKTOP], ['handy', PHONE]].map(async ([label, viewport]) => {
                const page = await open('neu', viewport);
                await visit(page, '');
                await shoot(page, `01-uebersicht-neuer-autor-${label}`, true);
            }));
        },
        async dashboards() {
            await Promise.all([
                ['autor', DESKTOP, 'light', '02-uebersicht-autor-desktop'], ['autor', PHONE, 'light', '02-uebersicht-autor-handy'],
                ['editor', PHONE, 'dark', '02-uebersicht-redaktion-handy-dunkel'],
            ].map(async ([person, viewport, theme, name]) => {
                const page = await open(person, viewport, theme);
                await visit(page, '');
                await shoot(page, name);
            }));
        },
        async newGuide() {
            const page = await open('neu');
            await visit(page, 'content/guides/new/');
            await richText(page, 1);
            await page.fill('.studio-title-input', 'Mein erster Leitfaden');
            await shoot(page, '03-neuer-leitfaden');
        },
        async sections() {
            const page = await open('autor');
            await visit(page, await find(page, 'Besser prompten'));
            await wholePage(page, '04-leitfaden-abschnitte-und-links');
        },
        async comparison() {
            const page = await open('autor');
            await visit(page, await find(page, 'ChatGPT, Claude'));
            await wholePage(page, '05-vergleich-mehrere-tools');
        },
        async translation() {
            const page = await open('autor');
            await visit(page, `${await find(page, 'Besser prompten')}?content=en`);
            await page.locator('.studio-editor-grid details summary').first().click();
            await richText(page, 1);
            await page.evaluate(() => scrollTo(0, 0));
            await shoot(page, '06-uebersetzung-mit-vergleichsfassung');
        },
        async images() {
            const page = await open('autor');
            await visit(page, 'media/');
            const files = [];
            for (const [name, colour] of [['workshop', '#2563a8'], ['entwurf', '#b45f1f'], ['ergebnis', '#2f7d4f']]) {
                const data = await page.evaluate(([label, fill]) => {
                    const canvas = Object.assign(document.createElement('canvas'), {width: 800, height: 600});
                    const context = canvas.getContext('2d');
                    context.fillStyle = fill;
                    context.fillRect(0, 0, 800, 600);
                    context.fillStyle = '#fff';
                    context.font = '700 90px sans-serif';
                    context.fillText(label, 60, 330);
                    return canvas.toDataURL('image/png').split(',')[1];
                }, [name, colour]);
                files.push({name: `${name}.png`, mimeType: 'image/png', buffer: Buffer.from(data, 'base64')});
            }
            const form = page.locator('form:has(input[type=file])').first();
            await form.locator('input[type=file]').setInputFiles(files);
            await Promise.all([page.waitForNavigation(), form.evaluate(element => element.requestSubmit())]);
            await visit(page, 'media/');
            await shoot(page, '07-bilder-bibliothek');
            await visit(page, await find(page, 'Besser prompten'));
            const id = await richText(page, 1);
            await page.evaluate(name => tinymce.get(name).execCommand('mceImage'), id);
            await page.locator('.tox-dialog .tox-browse-url').click();
            await page.waitForSelector('#image-dialog[open] img');
            await shoot(page, '07-bildauswahl-im-texteditor');
        },
        async versions() {
            const page = await open('autor');
            const address = await find(page, 'Protokoll in Aufgaben');
            await visit(page, address);
            await page.fill('.studio-title-input', 'Aus dem Protokoll wird eine Aufgabenliste');
            await save(page);
            await visit(page, `${address}history/`);
            await shoot(page, '08-versionsverlauf');
            await page.locator('.studio-row-title').nth(2).click();
            await page.waitForURL(/history\/\d+/);
            await shoot(page, '08-versionsvergleich-vor-wiederherstellung', true);
            await page.click('button[data-confirm*="wiederherstellen"]');
            await page.waitForSelector('#confirm-dialog[open]');
            await shoot(page, '08-wiederherstellung-bestaetigen');
            await confirm(page);
            await shoot(page, '08-nach-der-wiederherstellung');
        },
        async problems() {
            const page = await open('autor'), second = await page.context().newPage();
            await visit(page, 'content/usecases/new/');
            await page.fill('.studio-title-input', 'Protokolle auswerten');
            await save(page);
            await page.evaluate(() => scrollTo(0, 0));
            await shoot(page, '09-fehler-fehlende-angabe', true);

            const address = await find(page, 'Prompt idea 01');
            await visit(page, address);
            await visit(second, address);
            await page.fill('.studio-title-input', 'Im ersten Fenster geändert');
            await save(page);
            await second.fill('.studio-title-input', 'Im zweiten Fenster geändert');
            await save(second);
            await shoot(second, '09-konflikt-zwei-fenster');
        },
        async review() {
            const page = await open('editor');
            await visit(page, 'reviews/');
            await shoot(page, '10-pruefungen');
            await page.click('text=Newsletter-Betreffzeilen');
            await page.waitForURL(/reviews\/prompts/);
            await shoot(page, '10-pruefseite');
            await page.click('button[value=rework]');
            await page.waitForSelector('#note_error');
            await shoot(page, '10-pruefseite-begruendung-fehlt');
            const phone = await open('editor', PHONE);
            await phone.goto(page.url());
            await shoot(phone, '10-pruefseite-handy');
        },
        async lists() {
            const [wide, dark, phone] = await Promise.all([open('autor'), open('autor', DESKTOP, 'dark'), open('autor', PHONE)]);
            await visit(wide, 'content/');
            await shoot(wide, '11-inhaltsliste-desktop');
            await visit(dark, await find(dark, 'Besser prompten'));
            await richText(dark, 1);
            await dark.evaluate(() => scrollTo(0, 0));
            await shoot(dark, '11-editor-dunkel');
            await visit(phone, await find(phone, 'Ein außergewöhnlich langer'));
            await richText(phone, 0);
            await phone.evaluate(() => scrollTo(0, 0));
            await shoot(phone, '11-langer-titel-handy');
        },
        async catalogue() {
            const page = await open('admin2');
            await visit(page, 'tools/');
            await page.click('text=ChatGPT');
            await page.waitForURL(/tools\/\d+/);
            await page.waitForTimeout(500);
            await page.fill('[name$="vendor"]', 'OpenAI');
            await save(page);
            const address = page.url().split('/studio/')[1].split('?')[0];
            await visit(page, address);
            await shoot(page, '12-tool-bearbeiten');
            await visit(page, `${address}history/`);
            await shoot(page, '12-tool-versionsverlauf');
            await page.locator('.studio-row-title').nth(1).click();
            await page.waitForURL(/history\/\d+/);
            await shoot(page, '12-tool-version-wiederherstellen', true);
        },
    };

    // Each picture stands for itself; one that fails does not stop the rest.
    let failed = false;
    const names = Object.keys(shots);
    for (let index = 0; index < names.length; index += 3) {
        await Promise.all(names.slice(index, index + 3).map(async name => {
            try {
                await shots[name]();
                console.log(`ok      ${name}`);
            } catch (error) {
                failed = true;
                console.log(`FAILED  ${name}\n${error.stack}`);
            }
        }));
    }
    await browser.close();
    process.exit(failed ? 1 : 0);
})();
