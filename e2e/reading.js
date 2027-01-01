// Reading a long text: how much air it has, and what its terms mean.
const assert = require('assert');
const {BASE, contrast, launch, openPage, play, ratios, refuseCookies} = require('./browser');

const GUIDE = '/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/';
const LONG = [
    GUIDE, '/de/guides/alle-gestaltungsblocke-im-einsatz-de/', '/de/guides/sprungmarken-und-codebeispiele-de/',
    '/en/guides/all-layout-blocks-in-use-en/', '/de/ai-history/', '/de/usecases/protokolle-in-einer-kanzlei-schreiben-de/',
];
const TERMS = '/de/usecases/bewerbungen-sichten-ohne-menschen-zu-ubersehen-de/';
const VIEWS = ['compact', 'standard', 'spacious'];

const path = page => new URL(page.url()).pathname;
const choose = (page, view) => page.click(`.reading-switch label:has([value=${view}])`);
const chosen = page => page.evaluate(() => [document.documentElement.dataset.reading, document.querySelector('.reading-switch :checked')?.value]);
const stored = page => page.evaluate(() => localStorage.getItem('mentoroai-reading'));
// Everything the view may and may not change.
const measure = page => page.evaluate(() => {
    const text = [...document.querySelectorAll('.detail-body p:not([class])')].find(p => p.textContent.length > 100 && !p.closest('[class*=history-], .not-prose, .alert'));
    const style = getComputedStyle(text);
    return {
        height: document.querySelector('[data-reading-view]').offsetHeight, line: parseFloat(style.lineHeight) / parseFloat(style.fontSize),
        size: style.fontSize, width: text.offsetWidth, words: document.querySelector('main').textContent.replace(/\s+/g, ' ').length,
    };
});

const flows = [
    ['the text gets more or less air, but keeps its size, width and words', async ({reader, phone}) => {
        for (const page of [reader, phone]) {
            await page.goto(BASE + GUIDE);
            const seen = {};
            for (const view of VIEWS) {
                await choose(page, view);
                assert.deepEqual(await chosen(page), [view, view]);
                seen[view] = await measure(page);
            }
            assert(seen.compact.height < seen.standard.height && seen.standard.height < seen.spacious.height, JSON.stringify(seen));
            assert(seen.compact.line >= 1.5 && seen.compact.line < seen.standard.line && seen.standard.line < seen.spacious.line, JSON.stringify(seen));
            for (const key of ['size', 'width', 'words']) assert.equal(new Set(VIEWS.map(view => seen[view][key])).size, 1, key);
            await choose(page, 'standard');
        }
    }],
    ['the choice stays on the next page and in the other language, until it is taken back', async ({reader}) => {
        await reader.goto(BASE + GUIDE);
        await choose(reader, 'spacious');
        assert.equal(await stored(reader), 'spacious');
        for (const url of ['/de/ai-history/', '/en/guides/all-layout-blocks-in-use-en/']) {
            await reader.goto(BASE + url);
            assert.deepEqual(await chosen(reader), ['spacious', 'spacious'], url);
        }
        await choose(reader, 'standard');
        assert.equal(await stored(reader), null);
        await reader.goBack();
        await reader.waitForFunction(() => document.documentElement.dataset.reading === 'standard' && document.querySelector('.reading-switch [value=standard]').checked);
    }],
    ['it is chosen with the keyboard and the focus stays', async ({reader}) => {
        await reader.goto(BASE + GUIDE);
        await reader.focus('.reading-switch [value=standard]');
        await reader.keyboard.press('ArrowRight');
        assert.deepEqual(await chosen(reader), ['spacious', 'spacious']);
        await reader.keyboard.press('ArrowLeft');
        await reader.keyboard.press('ArrowLeft');
        assert.deepEqual(await chosen(reader), ['compact', 'compact']);
        assert.equal(await reader.evaluate(() => document.activeElement.value), 'compact');
        await choose(reader, 'standard');
    }],
    ['no view makes a page wider than the screen, also with text twice as large', async ({browser}) => {
        const page = await openPage(browser, {viewport: {width: 320, height: 800}});
        await refuseCookies(page);
        const wide = [];
        for (const url of LONG) {
            await page.goto(BASE + url);
            for (const [width, size] of [[320, 100], [320, 200], [768, 100], [1280, 100]]) {
                await page.setViewportSize({width, height: 800});
                await page.evaluate(value => { document.documentElement.style.fontSize = `${value}%`; }, size);
                for (const view of VIEWS) {
                    await page.evaluate(value => document.querySelector(`.reading-switch [value=${value}]`).click(), view);
                    const excess = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
                    if (excess > 0) wide.push(`${url} ${view} at ${width}, ${size} %: ${excess}`);
                }
            }
        }
        assert.deepEqual(wide, []);
        await page.context().close();
    }],
    ['the current choice can be read in both colour themes', async ({reader}) => {
        for (const theme of ['dark', 'light']) {
            await reader.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
            await reader.goto(BASE + GUIDE);
            assert(await contrast(reader, '.reading-switch label:has(:checked)') >= 4.5, theme);
            assert(await contrast(reader, '.reading-switch label:not(:has(:checked))') >= 4.5, theme);
        }
    }],
    ['other areas ignore the choice', async ({reader}) => {
        const height = async () => {
            await reader.goto(`${BASE}/de/prompt-studio/`);
            return reader.evaluate(() => document.querySelector('main').offsetHeight);
        };
        const before = await height();
        await reader.evaluate(() => localStorage.setItem('mentoroai-reading', 'spacious'));
        assert.equal(await height(), before);
        await reader.evaluate(() => localStorage.setItem('mentoroai-reading', '"><b>'));
        await reader.goto(BASE + GUIDE);
        assert.deepEqual(await chosen(reader), ['standard', 'standard']);
        await reader.evaluate(() => localStorage.removeItem('mentoroai-reading'));
    }],
    ['where nothing may be stored, the choice holds for the page', async ({browser}) => {
        const page = await openPage(browser);
        await refuseCookies(page);
        await page.addInitScript(() => {
            Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('blocked', 'SecurityError'); }});
        });
        await page.goto(BASE + GUIDE);
        assert.deepEqual(await chosen(page), ['standard', 'standard']);
        await choose(page, 'compact');
        assert.deepEqual(await chosen(page), ['compact', 'compact']);
        await page.reload();
        assert.deepEqual(await chosen(page), ['standard', 'standard']);
        assert.deepEqual(page.problems, []);
        await page.context().close();
    }],
    ['without JavaScript there is the standard view and no switch', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false});
        const page = await context.newPage();
        await page.goto(BASE + GUIDE);
        assert.equal(await page.isVisible('.reading-switch'), false);
        assert(await page.isVisible('.detail-body p'));
        await context.close();
    }],
    ['a linked term is explained beside its link, and the page stays where it is', async ({reader, phone}) => {
        for (const page of [reader, phone]) {
            await page.goto(BASE + TERMS);
            const requests = [];
            // Firefox fetches the icon for its tab when it likes. That is not the page asking.
            const icons = await page.$$eval('link[rel*="icon"]', links => links.map(link => link.href));
            page.on('request', request => { if (!icons.includes(request.url())) requests.push(request.url()); });
            const link = page.locator('.term-link', {hasText: 'Token'});
            await link.scrollIntoViewIfNeeded();
            const before = await page.evaluate(() => scrollY);
            await (page === phone ? link.tap() : link.click());
            await page.waitForSelector('#term-note', {state: 'visible'});
            assert.equal(await page.textContent('#term-note-title'), 'Token');
            assert.equal(await page.textContent('#term-note-text'), 'Kleinster Textbaustein, mit dem ein Modell rechnet.');
            assert.equal(await link.getAttribute('aria-expanded'), 'true');
            const [box, at] = [await page.locator('#term-note').boundingBox(), await link.boundingBox()];
            const {width, height} = page.viewportSize();
            assert(box.x >= 0 && box.x + box.width <= width && box.y >= 0 && box.y + box.height <= height, JSON.stringify(box));
            assert(box.y >= at.y + at.height || box.y + box.height <= at.y, 'the note covers its link');
            assert.equal(await page.evaluate(() => scrollY), before);
            // The link closes it again, and so does a click beside it.
            await (page === phone ? link.tap() : link.click());
            await page.waitForSelector('#term-note', {state: 'hidden'});
            await page.waitForTimeout(450);
            await link.click();
            await page.waitForSelector('#term-note', {state: 'visible'});
            await page.click('h1');
            await page.waitForSelector('#term-note', {state: 'hidden'});
            assert.equal(await link.getAttribute('aria-expanded'), 'false');
            assert.equal(path(page), TERMS);
            assert.deepEqual(requests, []);
            await page.waitForTimeout(450);
            await link.click();
            await Promise.all([page.waitForNavigation(), page.click('#term-note a')]);
            assert.equal(path(page), '/de/glossary/token/');
        }
    }],
    ['terms are explained with the keyboard, and the focus comes back to the link', async ({reader}) => {
        await reader.goto(BASE + TERMS);
        const focused = () => reader.evaluate(() => document.activeElement.textContent.trim() || document.activeElement.getAttribute('aria-label'));
        await reader.focus('.term-link:has-text("Halluzination")');
        await reader.keyboard.press('Enter');
        await reader.waitForSelector('#term-note', {state: 'visible'});
        assert.equal(await reader.evaluate(() => document.activeElement.id), 'term-note');
        assert.equal(await reader.getAttribute('#term-note', 'aria-labelledby'), 'term-note-title');
        await reader.keyboard.press('Escape');
        await reader.waitForSelector('#term-note', {state: 'hidden'});
        assert.equal(await focused(), 'Halluzination');
        await reader.waitForTimeout(450);
        await reader.keyboard.press('Enter');
        await reader.focus('#term-note a');
        await reader.keyboard.press('Tab');
        await reader.waitForSelector('#term-note', {state: 'hidden'});
        assert.equal(await focused(), 'Halluzination');
        await reader.waitForTimeout(450);
        await reader.keyboard.press('Enter');
        await reader.focus('#term-note button');
        await reader.keyboard.press('Enter');
        await reader.waitForSelector('#term-note', {state: 'hidden'});
        assert.equal(await focused(), 'Halluzination');
    }],
    ['only links in the running text are explained, in the language of the page', async ({reader}) => {
        await reader.goto(BASE + TERMS);
        assert.deepEqual(await reader.locator('.term-link').allTextContents(), ['Token', 'Kontextfenster', 'Halluzination']);
        // Linked in English, explained in German.
        await reader.click('.term-link:has-text("Kontextfenster")');
        assert((await reader.textContent('#term-note-text')).startsWith('Menge an Text'));
        assert.equal(await reader.getAttribute('#term-note a', 'href'), '/de/glossary/kontextfenster/');
        await reader.keyboard.press('Escape');
        // Everything else leads where it always did.
        for (const [text, target] of [['Agent', '/de/glossary/agent/'], ['alter Begriff', '/de/glossary/weg/']]) {
            await reader.goto(BASE + TERMS);
            await Promise.all([reader.waitForNavigation(), reader.click(`.detail-body a:has-text("${text}")`)]);
            assert.equal(path(reader), target);
        }
    }],
    ['a term opens in a new tab as asked, and without JavaScript on its page', async ({browser, reader}) => {
        await reader.goto(BASE + TERMS);
        const [tab] = await Promise.all([
            reader.context().waitForEvent('page'),
            reader.click('.term-link:has-text("Token")', {modifiers: ['ControlOrMeta']}),
        ]);
        await tab.waitForURL('**/de/glossary/token/');
        await tab.close();
        assert.equal(await reader.isVisible('#term-note'), false);
        const context = await browser.newContext({javaScriptEnabled: false});
        const page = await context.newPage();
        await page.goto(BASE + TERMS);
        assert.equal(await page.locator('#term-note').count(), 0);
        await Promise.all([page.waitForNavigation(), page.click('.detail-body a:has-text("Token")')]);
        assert.equal(path(page), '/de/glossary/token/');
        await context.close();
    }],
    ['links in a notice can be read and recognised on every ground, in both colours', async ({browser}) => {
        const page = await openPage(browser);
        await refuseCookies(page);
        for (const theme of ['light', 'dark']) {
            await page.evaluate(name => localStorage.setItem('mentoroai-theme', `mentoroai-${name}`), theme);
            await page.goto(BASE + TERMS);
            // Every box an article can contain, also those of earlier blueprints, with a term and another link.
            const boxes = await page.evaluate(() => {
                const kinds = ['info', 'success', 'warning', 'error'];
                const classes = [...kinds.map(kind => `alert alert-${kind}`), ...kinds.map(kind => `alert alert-soft alert-${kind} text-base-content`),
                    'alert bg-base-200 border border-base-300', 'border border-base-300 bg-base-200 rounded-lg p-4', 'border border-primary bg-base-100 rounded-lg p-4'];
                const term = document.querySelector('.term-link');
                const text = term.closest('.prose');
                for (const name of classes) {
                    const box = document.createElement('div');
                    box.className = `not-prose ${name} my-6 a-notice`;
                    box.innerHTML = '<div><p class="text-base">Siehe <a href="/de/guides/">Leitfäden</a> und </p></div>';
                    box.querySelector('p').append(term.cloneNode(true));
                    text.append(box);
                }
                return classes;
            });
            const links = page.locator('.a-notice a');
            assert.equal(await links.count(), boxes.length * 2);
            for (let index = 0; index < boxes.length * 2; index += 1) {
                const link = links.nth(index);
                const name = `${boxes[index >> 1]}, ${await link.textContent()}, ${theme}`;
                const full = index < 8;
                const look = () => link.evaluate((element, coloured) => {
                    const box = getComputedStyle(element.closest('.a-notice'));
                    const style = getComputedStyle(element);
                    const ground = style.backgroundColor === 'rgba(0, 0, 0, 0)' ? box.backgroundColor : style.backgroundColor;
                    return {
                        underlined: style.textDecorationLine === 'underline', ring: style.outlineStyle,
                        text: [style.color, ground], line: [coloured ? style.textDecorationColor : style.color, ground], outline: [style.outlineColor, box.backgroundColor],
                    };
                }, full);
                await page.mouse.move(0, 0);
                const states = [await look()];
                await link.hover();
                states.push(await look());
                await page.keyboard.press('Shift');
                await link.focus();
                const focused = await look();
                states.push(focused);
                for (const state of states) {
                    assert(state.underlined, `${name}: no underline`);
                    const [text, line] = await ratios(page, [state.text, state.line]);
                    assert(text >= 4.5, `${name}: text ${text.toFixed(2)}`);
                    assert(line >= 3, `${name}: underline ${line.toFixed(2)}`);
                }
                assert.equal(focused.ring, 'solid', `${name}: no ring`);
                const [ring] = await ratios(page, [focused.outline]);
                assert(ring >= 3, `${name}: ring ${ring.toFixed(2)}`);
            }
        }
        await page.context().close();
    }],
    ['a note fits the narrowest screen with large text, in every view and both colours', async ({browser}) => {
        const page = await openPage(browser, {viewport: {width: 320, height: 560}, hasTouch: true});
        await refuseCookies(page);
        for (const [theme, view, size] of [['light', 'compact', 100], ['dark', 'spacious', 200]]) {
            await page.evaluate(([colours, air]) => {
                localStorage.setItem('mentoroai-theme', `mentoroai-${colours}`);
                localStorage.setItem('mentoroai-reading', air);
            }, [theme, view]);
            await page.goto(BASE + TERMS);
            await page.evaluate(value => { document.documentElement.style.fontSize = `${value}%`; }, size);
            // A definition as long as they get.
            await page.locator('.term-link').first().tap();
            await page.evaluate(() => { document.getElementById('term-note-text').textContent = 'Ein ziemlich langer Satz über ein Modell. '.repeat(12); });
            const box = await page.locator('#term-note').boundingBox();
            assert(box.x >= 0 && box.x + box.width <= 320 && box.height <= 560, `${theme}: ${JSON.stringify(box)}`);
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            await page.locator('#term-note a').scrollIntoViewIfNeeded();
            for (const part of ['#term-note-text', '#term-note a']) assert(await contrast(page, part) >= 4.5, `${theme} ${part}`);
        }
        assert.deepEqual(page.problems, []);
        await page.context().close();
    }],
];

(async () => {
    const browser = await launch();
    const reader = await openPage(browser);
    const phone = await openPage(browser, {viewport: {width: 390, height: 800}, hasTouch: true});
    for (const page of [reader, phone]) await refuseCookies(page);
    const failed = await play(flows, {browser, reader, phone}, [reader, phone]);
    await browser.close();
    process.exit(failed);
})();
