// Reading a long text: how much air it has.
const assert = require('assert');
const {BASE, contrast, launch, openPage, play, refuseCookies} = require('./browser');

const GUIDE = '/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/';
const LONG = [
    GUIDE, '/de/guides/alle-gestaltungsblocke-im-einsatz-de/', '/de/guides/sprungmarken-und-codebeispiele-de/',
    '/en/guides/all-layout-blocks-in-use-en/', '/de/ai-history/', '/de/usecases/protokolle-in-einer-kanzlei-schreiben-de/',
];
const VIEWS = ['compact', 'standard', 'spacious'];

const choose = (page, view) => page.click(`.reading-switch label:has([value=${view}])`);
const chosen = page => page.evaluate(() => [document.documentElement.dataset.reading, document.querySelector('.reading-switch :checked')?.value]);
const stored = page => page.evaluate(() => localStorage.getItem('mentoroai-reading'));
// Everything the view may and may not change.
const measure = page => page.evaluate(() => {
    const text = [...document.querySelectorAll('.detail-body p:not([class])')].find(p => p.textContent.length > 100 && !p.closest('[class*=history-], .not-prose, .alert'));
    const style = getComputedStyle(text);
    return {
        height: document.querySelector('.reading-view').offsetHeight, line: parseFloat(style.lineHeight) / parseFloat(style.fontSize),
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
