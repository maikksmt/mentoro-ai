// Shared by the flows and the screenshots.
const assert = require('assert');
const playwright = require('playwright');

// chromium, firefox or webkit
const engine = playwright[process.env.E2E_BROWSER || 'chromium'];

const BASE = process.env.E2E_BASE_URL || 'http://localhost:8010';
const PASSWORD = 'studio-test-1';
// A small PNG to upload.
const IMAGE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAKAAAABaCAIAAACwpMoFAAAA7ElEQVR4nO3RAQkAIQDAwPdzGcyIxjKFCOMuwWBjrv3R9b8O4C6D' +
    '4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyO' +
    'MzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO' +
    '4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4DiD4wyOMzjO4LgDLYsCMBjXQYwAAAAASUVORK5CYII=', 'base64');

// Google gets no requests from the tests, so that they never show up in the
// statistics of the site. The address is dropped inside the page, because
// catching requests turns off the cache of the browser: every page would load
// its fonts and scripts again, and leaving it early aborts them.
const GOOGLE = /^https:\/\/([\w-]+\.)*(googletagmanager|google-analytics|doubleclick|google)\.\w+\//;

async function launch() {
    const browser = await engine.launch();
    const newContext = browser.newContext.bind(browser);
    browser.newContext = async (options = {}) => {
        const context = await newContext(options);
        if (options.javaScriptEnabled === false) await context.route(GOOGLE, route => route.fulfill({status: 200, body: ''}));
        else {
            // What a page copies ends up in `window.copied`. The clipboard belongs to the person at
            // this computer, and Firefox and WebKit would write to it even without a window.
            await context.addInitScript(() => {
                const keep = async text => { window.copied = text; };
                Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: keep, write: keep, readText: async () => window.copied || ''}});
                const run = document.execCommand;
                document.execCommand = function (name, ...rest) { return /^(copy|cut|paste)$/i.test(name) || run.call(this, name, ...rest); };
            });
            await context.addInitScript(({source}) => {
                const google = new RegExp(source);
                const {get, set} = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {
                    configurable: true, enumerable: true, get, set(value) { if (!google.test(value)) set.call(this, value); },
                });
            }, {source: GOOGLE.source});
        }
        return context;
    };
    browser.newPage = async options => (await browser.newContext(options)).newPage();
    return browser;
}

async function signIn(browser, name, options = {}) {
    const context = await browser.newContext({viewport: {width: 1280, height: 900}, locale: 'de-DE', ...options});
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.problems = [];
    // Leaving a page while its editors load makes TinyMCE complain in Firefox
    // and WebKit. A file that is really missing shows up as a response.
    page.on('console', message => {
        if (message.type() === 'error' && !/^Failed to load (plugin|theme|model|language|icons)/.test(message.text())) page.problems.push(message.text());
    });
    page.on('response', response => {
        if (response.status() >= 400 && response.url().includes('/static/')) page.problems.push(`${response.status()} ${response.url()}`);
    });
    page.on('pageerror', error => page.problems.push(error.message));
    await page.goto(`${BASE}/accounts/login/`);
    await answerCookies(page);
    await page.fill('[name=login]', `${name}@example.test`);
    await page.fill('[name=password]', PASSWORD);
    await Promise.all([page.waitForURL(url => !url.pathname.includes('/login/')), page.press('[name=password]', 'Enter')]);
    // This leads to a public page, which fetches its service worker. Leaving before that is done would
    // interrupt the request, and WebKit on Linux writes that into the console as an error.
    await page.evaluate(() => { navigator.serviceWorker.ready.then(() => { window.workerIsReady = true; }); });
    await page.waitForFunction(() => window.workerIsReady || !document.querySelector('script[data-service-worker]'));
    return page;
}

async function switchLanguage(page, language) {
    await page.click('#language-trigger');
    await page.click(`#language-menu [value=${language}]`);
}

// A visitor.
async function openPage(browser, options) {
    const context = await browser.newContext({viewport: {width: 1280, height: 900}, locale: 'de-DE', ...options});
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.problems = [];
    page.on('pageerror', error => page.problems.push(error.message));
    return page;
}

// Contrasts as WCAG counts them, for pairs of colours in any notation. A colour
// that lets something through is mixed with the second one, the ground.
function ratios(page, pairs) {
    return page.evaluate(list => {
        const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
        const luminance = colours => {
            for (const colour of colours) {
                canvas.fillStyle = colour;
                canvas.fillRect(0, 0, 1, 1);
            }
            return Array.from(canvas.getImageData(0, 0, 1, 1).data).slice(0, 3).map(value => value / 255)
                .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
                .reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
        };
        return list.map(([colour, ground]) => {
            const [low, high] = [luminance([ground, colour]), luminance([ground])].sort((a, b) => a - b);
            return (high + 0.05) / (low + 0.05);
        });
    }, pairs);
}

// Contrast of an element's text against what is behind it.
async function contrast(page, selector) {
    const pair = await page.locator(selector).first().evaluate(async element => {
        await new Promise(done => setTimeout(done, 400));
        let behind = element;
        while (behind.parentElement && /^(transparent|rgba\(0, 0, 0, 0\))$/.test(getComputedStyle(behind).backgroundColor)) behind = behind.parentElement;
        return [getComputedStyle(element).color, getComputedStyle(behind).backgroundColor];
    });
    return (await ratios(page, [pair]))[0];
}

// The consent dialog comes first for every visitor and covers the page.
// Until the choice is made, nothing behind the dialog can be used.
async function answerCookies(page) {
    if (!await page.locator('#klaro .cookie-modal').count()) return;
    await page.click('#klaro .cm-btn-decline');
    await page.waitForSelector('#klaro .cookie-modal', {state: 'detached'});
}

async function refuseCookies(page) {
    await page.goto(`${BASE}/de/`);
    await answerCookies(page);
}

// On a Mac "Home" and "End" scroll the page; the cursor obeys the command key.
const MAC = process.platform === 'darwin';
const LINE_START = MAC ? 'Meta+ArrowLeft' : 'Home', LINE_END = MAC ? 'Meta+ArrowRight' : 'End';
// Safari's Tab stops at fields only, unless its setting for every element is
// on. With the option key it stops at links and buttons too.
const TAB = MAC && process.env.E2E_BROWSER === 'webkit' ? 'Alt+Tab' : 'Tab';

async function richText(page, index) {
    const id = await page.locator('textarea[data-richtext]').nth(index).getAttribute('id');
    await page.evaluate(name => document.getElementById(name).closest('div').scrollIntoView(), id);
    await page.waitForFunction(name => window.tinymce && tinymce.get(name) && tinymce.get(name).initialized, id);
    return id;
}

async function typeRichText(page, index, text) {
    const id = await richText(page, index);
    await page.frameLocator(`#${id}_ifr`).locator('body').click();
    await page.keyboard.type(text);
    return id;
}

// Opens the library from the toolbar of that editor and takes a blueprint.
async function insertBlueprint(page, id, key) {
    // The cursor arrives a moment after the key that moved it.
    await page.waitForTimeout(100);
    await page.locator(`.tox-tinymce:has(#${id}_ifr) button[data-mce-name=blueprint]`).click();
    await page.click(`#blueprint-dialog [data-blueprint=${key}]`);
    await page.waitForSelector('#blueprint-dialog:not([open])', {state: 'attached'});
}

const submitWith = (page, selector) => Promise.all([page.waitForNavigation(), page.click(selector)]);
const save = page => submitWith(page, '[data-save-button]');

async function confirm(page) {
    await page.waitForSelector('#confirm-dialog[open]');
    await submitWith(page, '#confirm-ok');
}

// Plays the flows in order; later ones may build on earlier ones. Whatever a
// browser reports in its console counts as a failure.
async function play(flows, people, pages) {
    let failed = 0;
    for (const [name, flow] of flows) {
        try {
            await flow(people);
            assert.deepEqual(pages.flatMap(page => page.problems.splice(0)), []);
            console.log(`ok      ${name}`);
        } catch (error) {
            console.log(`FAILED  ${name}\n${error.stack}`);
            for (const page of pages) {
                const shown = await page.locator('#ps-status, #ps-dialog[open]').allInnerTexts().catch(() => []);
                console.log([`at ${page.url()}`, ...shown, ...page.problems.splice(0)].filter(Boolean).join('\n'));
            }
            failed = 1;
        }
    }
    return failed;
}

module.exports = {BASE, IMAGE, LINE_END, LINE_START, TAB, confirm, contrast, insertBlueprint, launch, openPage, play, ratios, refuseCookies, richText, save, signIn, submitWith, switchLanguage, typeRichText};
