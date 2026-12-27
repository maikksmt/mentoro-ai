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
    await page.fill('[name=login]', `${name}@example.test`);
    await page.fill('[name=password]', PASSWORD);
    await Promise.all([page.waitForURL(url => !url.pathname.includes('/login/')), page.press('[name=password]', 'Enter')]);
    return page;
}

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
            for (const page of pages) page.problems.length = 0;
            console.log(`FAILED  ${name}\n${error.stack}`);
            failed = 1;
        }
    }
    return failed;
}

module.exports = {BASE, IMAGE, confirm, engine, insertBlueprint, play, richText, save, signIn, submitWith, typeRichText};
