// The page "The History of Artificial Intelligence": reading, jumping,
// filtering, in both languages and themes, with and without JavaScript.
const assert = require('assert');
const {BASE, contrast, launch, openPage, play, refuseCookies, switchLanguage} = require('./browser');

const URLS = {de: `${BASE}/de/ai-history/`, en: `${BASE}/en/ai-history/`};
const WIDTHS = [320, 390, 768, 1024, 1440];
const CHAPTERS = ['foundations', 'new-field', 'hopes-and-limits', 'expert-systems', 'learning-from-data', 'deep-learning', 'transformers', 'generative-ai'];

const excess = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
// Below everything that sticks to the top, and on the screen.
const arrived = (page, id) => page.waitForFunction(id => {
    const {top, bottom} = document.getElementById(id).getBoundingClientRect();
    const covers = ['header', '.history .toc'].map(name => document.querySelector(name))
        .filter(element => getComputedStyle(element).position === 'sticky' && !(element.matches('.toc') && innerWidth >= 1024))
        .map(element => element.getBoundingClientRect().bottom);
    return top >= Math.max(0, ...covers) - 1 && bottom <= innerHeight;
}, id);

const flows = [
    ['the outline leads to every chapter and marks it', async ({reader}) => {
        await reader.goto(URLS.de);
        for (const id of [...CHAPTERS, 'conclusion', 'sources']) {
            await reader.click(`[data-outline] a[href="#${id}"]`);
            await arrived(reader, id);
            await reader.waitForSelector(`[data-outline] a[href="#${id}"][aria-current]`);
        }
    }],
    ['on a phone the outline stays within reach and folds after a choice', async ({phone}) => {
        await phone.goto(URLS.de);
        await phone.evaluate(() => scrollTo(0, 12000));
        const summary = phone.locator('[data-outline] summary');
        assert(await summary.evaluate(element => {
            const {top, bottom} = element.getBoundingClientRect();
            return top > 0 && bottom < 200;
        }));
        await summary.tap();
        await phone.locator('[data-outline] a[href="#deep-learning"]').tap();
        await arrived(phone, 'deep-learning');
        assert.equal(await phone.locator('[data-outline]').getAttribute('open'), null);
    }],
    ['the timeline is narrowed with the keyboard and leads to the passage', async ({reader}) => {
        await reader.goto(URLS.en);
        const visible = () => reader.locator('.history-timeline > li:visible').count();
        const all = await visible();
        await reader.focus('[name=history-line][value=all]');
        await reader.keyboard.press('ArrowDown');
        assert(await reader.isChecked('[name=history-line][value=rules]'));
        const rules = await visible();
        assert(rules > 2 && rules < all / 2);
        assert.equal(await reader.locator('.history-timeline > li[data-line=rules]').count(), rules);
        const link = reader.locator('.history-timeline > li:visible a').first();
        const target = (await link.getAttribute('href')).slice(1);
        await link.focus();
        await reader.keyboard.press('Enter');
        await arrived(reader, target);
    }],
    ['a number leads to its source and back', async ({reader}) => {
        await reader.goto(`${URLS.de}#foundations`);
        const number = reader.locator('#foundations-computability ~ p .history-cite a').first();
        const [text, target] = [await number.textContent(), await number.getAttribute('href')];
        await number.click();
        await arrived(reader, target.slice(1));
        assert.equal(await reader.locator(target).getAttribute('value'), text);
        await reader.goBack();
        await reader.waitForFunction(() => location.hash === '#foundations');
    }],
    ['switching the language stays on the page', async ({reader}) => {
        await reader.goto(URLS.de);
        await Promise.all([reader.waitForNavigation(), switchLanguage(reader, 'en')]);
        assert.equal(reader.url(), URLS.en);
        assert.equal(await reader.getAttribute('html', 'lang'), 'en');
    }],
    ['every picture arrives, and none moves the text', async ({reader}) => {
        await reader.goto(URLS.de);
        // The real place of every text: the height of the page is rounded to
        // whole pixels and may jump by one although nothing has moved visibly.
        const places = () => reader.evaluate(() => [...document.querySelectorAll('.history :is(h1, h2, h3, h4, p, li, figcaption)')]
            .map(text => text.getBoundingClientRect().top + window.scrollY));
        const before = await places();
        await reader.evaluate(() => document.querySelectorAll('.history img').forEach(image => { image.loading = 'eager'; }));
        await reader.waitForFunction(() => [...document.querySelectorAll('.history img')].every(image => image.complete && image.naturalWidth));
        const moved = (await places()).map((place, index) => Math.abs(place - before[index]));
        assert(Math.max(...moved) < 1, `a text moved by ${Math.max(...moved)} px`);
    }],
    ['the page is never wider than the screen, in both languages', async ({reader}) => {
        const wide = [];
        for (const [language, url] of Object.entries(URLS)) {
            await reader.goto(url);
            for (const width of WIDTHS) {
                await reader.setViewportSize({width, height: 900});
                if (await excess(reader) > 0) wide.push(`${language} at ${width}`);
            }
            await reader.setViewportSize({width: 320, height: 640});
            await reader.addStyleTag({content: 'html { font-size: 200% !important; }'});
            if (await excess(reader) > 0) wide.push(`${language} at 320 with large text`);
            await reader.setViewportSize({width: 1280, height: 900});
        }
        assert.deepEqual(wide, []);
    }],
    ['text is easy to read on every ground, light and dark', async ({reader}) => {
        const samples = [
            '.history-stand', '.history-figure figcaption', '.history-credit a', '.history-year', '.is-turning > .history-year', '.history-line',
            '.history-period', '.history-number', '.history-cite a', '.history-turning h4 span', '.history-turning p', '.history-person-role',
            '.history-graphic figcaption', '.hg-lines td.is-quiet', '.hg-lines .is-joined td', '.hg-tokens span:nth-child(5) small', '.hg-media p',
            '.history-outlook-note', '.history-sources a',
        ];
        for (const theme of ['light', 'dark']) {
            await reader.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
            await reader.goto(URLS.de);
            for (const sample of samples) {
                const value = await contrast(reader, `.history ${sample} >> nth=-1`);
                assert(value >= 4.5, `${theme} ${sample}: ${value}`);
            }
        }
    }],
    ['everything is there without JavaScript, the filter too', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 800}});
        const page = await context.newPage();
        await page.goto(URLS.de);
        for (const id of CHAPTERS) assert(await page.locator(`#${id}`).isVisible());
        assert.equal(await page.locator('.history-graphic:visible').count(), 10);
        const all = await page.locator('.history-timeline > li:visible').count();
        await page.locator('[name=history-line][value=machines]').check();
        assert(await page.locator('.history-timeline > li:visible').count() < all);
        await page.locator('[data-outline] summary').click();
        await page.locator('[data-outline] a[href="#sources"]').click();
        assert(page.url().endsWith('#sources'));
        await context.close();
    }],
];

(async () => {
    const browser = await launch();
    const reader = await openPage(browser);
    const phone = await openPage(browser, {viewport: {width: 390, height: 800}, hasTouch: true});
    await refuseCookies(reader);
    await refuseCookies(phone);
    const failed = await play(flows, {browser, reader, phone}, [reader, phone]);
    await browser.close();
    process.exit(failed);
})();
