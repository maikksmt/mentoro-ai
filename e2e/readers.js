// What readers do on the website: find, read, copy, switch, on a computer and
// on a phone, with and without JavaScript.
const assert = require('assert');
const {BASE, engine, play, signIn} = require('./browser');

const GUIDE = 'KI verstehen und nutzen: der Einstieg';
const WIDTHS = [320, 390, 768, 1024, 1440, 1920];
const PAGES = [
    '/de/', '/en/', '/de/guides/', '/de/prompts/', '/de/catalog/', '/de/catalog/chatgpt/', '/de/usecases/', '/de/prompt-studio/',
    '/de/prompts/?tool=chatgpt', '/de/prompts/besprechung-vorbereiten-de/', '/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/',
    '/de/guides/alle-gestaltungsblocke-im-einsatz-de/', '/de/glossary/', '/de/search/?q=KI', '/de/what-to-find/',
    '/de/newsletter/', '/accounts/login/', '/de/legal/privacy/',
];

// A prompt as the copy button has always turned it into plain text.
const PROMPT = 'Du bist Expertin für klare Sprache. Besprechung vorbereiten.\n\nBeachte dabei:\n\n- Zielgruppe: [Zielgruppe]\n'
    + '- Länge: höchstens [Anzahl] Wörter\n- Ton: freundlich und sachlich\nStelle zuerst Rückfragen, wenn dir Angaben fehlen.\n\n'
    + 'Text:\n[Text einfügen]';

const heading = page => page.textContent('h1').then(text => text.trim());
const path = page => new URL(page.url()).pathname;
const follow = (page, link) => Promise.all([page.waitForNavigation(), link.click()]);

const flows = [
    ['cookies can be refused with one click and the choice is kept', async ({reader, phone}) => {
        await refuseCookies(reader);
        await refuseCookies(phone);
        await reader.reload();
        await reader.waitForTimeout(500);
        assert.equal(await reader.locator('#klaro .cookie-modal').count(), 0);
    }],
    ['a newcomer sees what is offered and reaches the first guide', async ({reader}) => {
        await reader.goto(`${BASE}/de/`);
        assert.equal(await reader.locator('.home-entry-card').count(), 6);
        await follow(reader, reader.locator('.home-paths a').first());
        assert.equal(await heading(reader), GUIDE);
    }],
    ['the outline leads through a long guide', async ({reader}) => {
        const links = reader.locator('[data-outline] a');
        assert(await links.count() >= 3);
        const target = await links.nth(3).getAttribute('href');
        await links.nth(3).click();
        await reader.waitForFunction(id => {
            const top = document.querySelector(id).getBoundingClientRect().top;
            const header = document.querySelector('header').getBoundingClientRect().bottom;
            return top >= header && top < innerHeight / 2;
        }, target);
        await reader.waitForSelector(`[data-outline] a[href="${target}"][aria-current]`);
    }],
    ['a guide is found through the search', async ({reader}) => {
        await reader.goto(`${BASE}/de/`);
        await reader.fill('#home-search', 'Einstieg');
        await Promise.all([reader.waitForNavigation(), reader.press('#home-search', 'Enter')]);
        await follow(reader, reader.locator(`main a:has-text("${GUIDE}")`).first());
        assert.equal(await heading(reader), GUIDE);
    }],
    ['a search without a result offers a way on', async ({reader}) => {
        await reader.goto(`${BASE}/de/search/?q=Quastenflosser`);
        assert((await reader.textContent('main')).includes('Keine Ergebnisse'));
        await follow(reader, reader.locator('main a', {hasText: 'Glossar'}));
        assert(await reader.locator('.term-list li').count() > 0);
    }],
    ['a part of a name, another spelling and a typing error find the tool', async ({reader}) => {
        for (const text of ['chat', 'gpt', 'chat gpt', 'chatgtp']) {
            await reader.goto(`${BASE}/de/search/?q=${encodeURIComponent(text)}`);
            assert.equal((await reader.locator('.editorial-card .card-link').first().textContent()).trim(), 'ChatGPT', text);
        }
        assert.match(await reader.textContent('main [role=status]'), /chatgtp.*ChatGPT/s);
    }],
    ['results are narrowed to one type, and a term is explained', async ({reader}) => {
        await reader.goto(`${BASE}/de/search/?q=chat`);
        const all = await reader.locator('ol .editorial-card').count();
        await follow(reader, reader.locator('main a[href*="type=tool"]'));
        const tools = await reader.locator('ol .editorial-card').count();
        assert(tools > 0 && tools < all);
        assert.equal(await reader.inputValue('#search-input'), 'chat');
        await reader.goto(`${BASE}/de/search/?q=Token`);
        await follow(reader, reader.locator('#search-glossary-heading ~ dl a').first());
        assert.equal(await heading(reader), 'Token');
    }],
    ['a tool is found with category and search, and the filter can be undone', async ({reader}) => {
        await reader.goto(`${BASE}/de/catalog/`);
        const all = await reader.locator('.tool-card').count();
        await follow(reader, reader.locator('.filter-chip').nth(1));
        assert.equal(await reader.locator('.filter-chip[aria-current=true]').count(), 1);
        const name = (await reader.locator('.filter-chip[aria-current=true]').textContent()).trim();
        assert((await reader.textContent('.catalog-results-summary')).includes(name));
        assert(await reader.locator('.tool-card').count() < all);
        await reader.goto(`${BASE}/de/catalog/?q=ChatGPT`);
        await follow(reader, reader.locator('.tool-card .card-link').first());
        assert.equal(await heading(reader), 'ChatGPT');
        await reader.goBack();
        await follow(reader, reader.locator('.catalog-filter-reset'));
        assert.equal(await reader.locator('.tool-card').count(), all);
    }],
    ['a prompt is found and copied', async ({reader}) => {
        await reader.goto(`${BASE}/de/prompts/besprechung-vorbereiten-de/`);
        await reader.click('.copy-btn');
        await reader.waitForSelector('.copy-btn:has-text("Kopiert")');
        assert.equal(await reader.evaluate(() => window.copied), PROMPT);
        assert(await contrast(reader, '.copy-btn') >= 4.5);
        await reader.waitForSelector('.copy-btn:has-text("Prompt kopieren")');
    }],
    ['an example inside a guide can be copied, too', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        const text = (await reader.textContent('.code-frame pre')).trim();
        await reader.locator('.code-frame button').first().click();
        await reader.waitForFunction(() => window.copied);
        assert.equal((await reader.evaluate(() => window.copied)).trim().slice(0, 40), text.slice(0, 40));
    }],
    ['copied code keeps every space and blank line', async ({reader}) => {
        const examples = [
            'def greet(name):\n    text = """Hallo,\n\n  eingerückt   mit Abständen\n"""\n\n\n'
                + '    if name != "":\n        return text + name\n    return text\n',
            'model:\n  name: test\n  prompt: |\n    Zeile eins\n\n      Zeile drei\n  tags:\n    - a\n    - b\n',
            'for f in *.txt; do\n\tgrep -c "a  b" "$f" \\\n\t  && echo \'<ok>\'\ndone\n',
        ];
        await reader.goto(`${BASE}/de/guides/sprungmarken-und-codebeispiele-de/`);
        for (const [index, code] of examples.entries()) {
            await reader.evaluate(() => { window.copied = null; });
            await reader.locator('.code-frame button').nth(index).click();
            await reader.waitForFunction(() => window.copied);
            assert.equal(await reader.evaluate(() => window.copied), code);
        }
    }],
    ['every entry of the outline leads to its own heading', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/sprungmarken-und-codebeispiele-de/`);
        const links = reader.locator('[data-outline] a');
        const targets = await links.evaluateAll(all => all.map(link => {
            const target = document.getElementById(decodeURIComponent(link.hash.slice(1)));
            return [link.textContent.trim(), target && target.textContent.trim()];
        }));
        assert.equal(targets.length, 8);
        targets.forEach(([entry, heading]) => assert.equal(heading, entry));
        const ids = await reader.locator('[id]').evaluateAll(all => all.map(element => element.id));
        assert.deepEqual(ids.filter((id, index) => ids.indexOf(id) !== index), []);
        // The browser itself follows them, encoded characters included.
        for (const name of ['Über uns', 'Noch einmal Preise']) {
            await links.filter({hasText: name}).click();
            assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), name);
        }
        // Links an author wrote still lead where they did.
        await reader.locator('.content a', {hasText: 'Preisen'}).click();
        assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), 'Kosten im Überblick');
        await reader.locator('.content a', {hasText: 'über uns'}).click();
        assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), 'Über uns');
    }],
    ['language and colours are switched and stay', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        const before = await reader.getAttribute('html', 'data-theme');
        await reader.click('header .theme-swap');
        const after = await reader.getAttribute('html', 'data-theme');
        assert.notEqual(after, before);
        await Promise.all([reader.waitForNavigation(), reader.selectOption('header select[name=language]', 'en')]);
        assert.match(path(reader), /^\/en\/guides\/.+/);
        assert.equal(await heading(reader), 'Understand and use AI: start here');
        assert.equal(await reader.getAttribute('html', 'data-theme'), after);
        assert.equal(await reader.getAttribute('html', 'lang'), 'en');
    }],
    ['the open language list covers what is behind it', async ({browser}) => {
        for (const [theme, viewport] of [['dark', {width: 1280, height: 800}], ['light', {width: 1280, height: 800}], ['dark', {width: 390, height: 800}]]) {
            // An editor has a second row of links right below the list.
            const page = await signIn(browser, 'editor', {viewport, hasTouch: viewport.width < 500});
            await page.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
            await page.goto(`${BASE}/de/`);
            const list = page.locator('header select[name=language]');
            const colours = await list.evaluate(select => {
                const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
                const alpha = style => {
                    canvas.clearRect(0, 0, 1, 1);
                    canvas.fillStyle = style.backgroundColor;
                    canvas.fillRect(0, 0, 1, 1);
                    return canvas.getImageData(0, 0, 1, 1).data[3];
                };
                return {
                    options: [...select.options].map(option => alpha(getComputedStyle(option))),
                    list: CSS.supports('appearance: base-select') ? alpha(getComputedStyle(select, '::picker(select)')) : 255,
                };
            });
            assert.deepEqual(colours, {options: [255, 255], list: 255}, theme);
            for (const option of ['option:checked', 'option:not(:checked)']) {
                assert(await contrast(page, `header select[name=language] ${option}`) >= 4.5, `${theme} ${option}`);
            }
            await page.context().close();
        }
    }],
    ['the language is chosen with the keyboard and by touch', async ({reader, phone}) => {
        // Only where the page draws the list: Playwright cannot reach into the system's own.
        if (!await reader.evaluate(() => CSS.supports('appearance: base-select'))) return;
        await reader.goto(`${BASE}/de/prompts/`);
        await reader.focus('header select[name=language]');
        await reader.keyboard.press('Space');
        await reader.waitForSelector('header select[name=language]:open');
        await reader.keyboard.press('Escape');
        await reader.waitForSelector('header select[name=language]:not(:open)');
        await reader.keyboard.press('Space');
        await reader.keyboard.press('ArrowDown');
        await Promise.all([reader.waitForNavigation(), reader.keyboard.press('Enter')]);
        assert.equal(path(reader), '/en/prompts/');
        await phone.goto(`${BASE}/en/prompts/`);
        await phone.tap('header select[name=language]');
        await Promise.all([phone.waitForNavigation(), phone.tap('header select[name=language] option[value=de]')]);
        assert.equal(path(phone), '/de/prompts/');
    }],
    ['the menu on a phone works with the keyboard', async ({phone}) => {
        await phone.goto(`${BASE}/de/`);
        await phone.focus('#mobile-nav-trigger');
        await phone.keyboard.press('Enter');
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=true]');
        await phone.keyboard.press('Escape');
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=false]');
        assert.equal(await phone.evaluate(() => document.activeElement.id), 'mobile-nav-trigger');
        await phone.keyboard.press('Enter');
        await phone.locator('#mobile-nav-menu a').last().focus();
        await phone.evaluate(() => document.querySelector('.brand').focus());
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=false]');
        await phone.click('#mobile-nav-trigger');
        await follow(phone, phone.locator('#mobile-nav-menu a:has-text("Prompt Studio")'));
        assert.equal(path(phone), '/de/prompt-studio/');
    }],
    ['a message does not block the page below it', async ({browser}) => {
        const page = await browser.newPage({viewport: {width: 390, height: 800}, locale: 'de-DE'});
        await page.goto(`${BASE}/accounts/login/`);
        await page.fill('[name=login]', 'normal@example.test');
        await page.fill('[name=password]', 'studio-test-1');
        await Promise.all([page.waitForNavigation(), page.press('[name=password]', 'Enter')]);
        await page.waitForSelector('#toast-container .alert');
        const blocked = await page.evaluate(() => {
            const bottom = document.querySelector('#toast-container .alert:last-child').getBoundingClientRect().bottom;
            return [bottom + 30, innerHeight / 2, innerHeight - 30]
                .filter(y => document.elementFromPoint(innerWidth / 2, y).closest('#toast-container'));
        });
        assert.deepEqual(blocked, []);
        await page.close();
    }],
    ['no page is wider than the screen', async ({reader}) => {
        const wide = [];
        for (const url of PAGES) {
            await reader.goto(BASE + url);
            for (const width of WIDTHS) {
                await reader.setViewportSize({width, height: 900});
                const excess = await reader.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
                if (excess > 0) wide.push(`${url} at ${width}: ${excess}`);
            }
        }
        assert.deepEqual(wide, []);
        await reader.setViewportSize({width: 1280, height: 900});
    }],
    ['nor is one at 320 pixels with text twice as large', async ({reader}) => {
        const wide = [];
        await reader.setViewportSize({width: 320, height: 640});
        for (const url of [...PAGES, '/de/search/?q=Token', '/de/search/?q=Quastenflosser', '/de/usecases/']) {
            await reader.goto(BASE + url);
            await reader.addStyleTag({content: 'html { font-size: 200% !important; }'});
            const excess = await reader.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
            if (excess > 0) wide.push(`${url}: ${excess}`);
        }
        assert.deepEqual(wide, []);
        await reader.setViewportSize({width: 1280, height: 900});
    }],
    ['everything can be read without JavaScript', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 800}});
        const page = await context.newPage();
        await page.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        assert(await page.locator('main article').first().isVisible());
        await page.goto(`${BASE}/de/catalog/?q=ChatGPT`);
        assert.equal(await page.locator('.tool-card .card-link').first().textContent(), 'ChatGPT');
        await context.close();
    }],
];

// Contrast of an element's text against its own background.
function contrast(page, selector) {
    return page.locator(selector).first().evaluate(async element => {
        await new Promise(done => setTimeout(done, 400));
        const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
        const luminance = colour => {
            canvas.fillStyle = colour;
            canvas.fillRect(0, 0, 1, 1);
            return Array.from(canvas.getImageData(0, 0, 1, 1).data).slice(0, 3).map(value => value / 255)
                .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
                .reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
        };
        const style = getComputedStyle(element);
        const [low, high] = [luminance(style.color), luminance(style.backgroundColor)].sort((a, b) => a - b);
        return (high + 0.05) / (low + 0.05);
    });
}

// The consent dialog comes first for every visitor and covers the page.
async function refuseCookies(page) {
    await page.goto(`${BASE}/de/`);
    await page.click('#klaro .cm-btn-decline');
    await page.waitForSelector('#klaro .cookie-modal', {state: 'detached'});
}

async function openPage(browser, options) {
    const context = await browser.newContext({viewport: {width: 1280, height: 900}, locale: 'de-DE', ...options});
    // Reading the real clipboard needs a permission not every engine has.
    await context.addInitScript(() => {
        Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text; }}});
    });
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.problems = [];
    page.on('pageerror', error => page.problems.push(error.message));
    return page;
}

(async () => {
    const browser = await engine.launch();
    const reader = await openPage(browser);
    const phone = await openPage(browser, {viewport: {width: 390, height: 800}, hasTouch: true});
    const failed = await play(flows, {browser, reader, phone}, [reader, phone]);
    await browser.close();
    process.exit(failed);
})();
