// Losing the connection and getting it back. The browser talks to a proxy that can be
// cut, which works the same in every engine.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const http = require('http');
const {BASE, contrast, launch, play, refuseCookies, signIn} = require('./browser');

const PORT = Number(process.env.E2E_PROXY_PORT || 8019);
const SITE = `http://localhost:${PORT}`;
const target = new URL(BASE);
const line = {cut: false, failing: null, worker: null};

const proxy = http.createServer((request, response) => {
    if (line.cut) return request.socket.destroy();
    if (line.failing === request.url) return response.writeHead(500, {'Content-Type': 'text/html'}).end('<h1>Serverfehler</h1>');
    const upstream = http.request({host: target.hostname, port: target.port, path: request.url, method: request.method, headers: request.headers}, answer => {
        if (request.url !== '/service-worker.js' || !line.worker) {
            response.writeHead(answer.statusCode, answer.headers);
            return answer.pipe(response);
        }
        let script = '';
        answer.setEncoding('utf8').on('data', part => { script += part; }).on('end', () => {
            const {'content-length': _length, ...headers} = answer.headers;
            response.writeHead(200, headers).end(line.worker(script));
        });
    });
    upstream.on('error', () => response.destroy());
    request.pipe(upstream);
});
const cut = () => { line.cut = true; proxy.closeAllConnections(); };
const mend = () => { line.cut = false; };

// A visitor whose browser has had the time to keep the help pages.
async function visit(browser, options = {}) {
    const context = await browser.newContext({viewport: {width: 1280, height: 900}, locale: 'de-DE', ...options});
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.problems = [];
    page.on('pageerror', error => page.problems.push(error.message));
    await page.goto(`${SITE}/de/`);
    await ready(page);
    return page;
}
const ready = page => page.evaluate(() => navigator.serviceWorker.ready.then(({active}) => active.state === 'activated'
    || new Promise(done => active.addEventListener('statechange', () => active.state === 'activated' && done()))));
const kept = page => page.evaluate(async () => {
    const found = {};
    for (const name of await caches.keys()) found[name] = (await (await caches.open(name)).keys()).map(({url}) => new URL(url).pathname).sort();
    return found;
});
// For waiting until something is gone. open() would create a cache again that is deleted at that moment.
const names = page => page.evaluate(() => caches.keys());
const heading = page => page.locator('h1').first().innerText();
const until = async (check, what) => {
    for (let left = 60; left; left--) {
        if (await check()) return;
        await new Promise(done => setTimeout(done, 100));
    }
    assert.fail(what);
};

const flows = [
    ['a public page asked for without a connection shows help in its language, then loads', async ({page}) => {
        cut();
        for (const [address, title] of [['/de/guides/', 'Du bist anscheinend offline'], ['/en/glossary/?q=token', 'You seem to be offline'],
            ['/en/', 'You seem to be offline'], ['/de/usecases/unterricht-differenzieren-de/', 'Du bist anscheinend offline']]) {
            await page.goto(SITE + address);
            assert.equal(await heading(page), title, address);
            assert.equal(page.url(), SITE + address);
        }
        // Trying again too early shows the same page once more.
        await Promise.all([page.waitForNavigation(), page.click('a.main')]);
        assert.equal(await heading(page), 'Du bist anscheinend offline');
        mend();
        await Promise.all([page.waitForNavigation(), page.click('a.main')]);
        assert.equal(await heading(page), 'Unterricht differenzieren');
        await page.goto(`${SITE}/de/guides/`);
        assert(await page.locator('.card-link').count() > 3);
    }],
    ['the page loads by itself once the browser is back online', async ({page}) => {
        cut();
        await page.goto(`${SITE}/de/about/`);
        assert.equal(await heading(page), 'Du bist anscheinend offline');
        mend();
        await Promise.all([page.waitForNavigation(), page.evaluate(() => dispatchEvent(new Event('online')))]);
        assert.equal(await heading(page), 'Über MentoroAI');
    }],
    ['answers of the server stay what they are', async ({page}) => {
        for (const [address, status] of [['/de/guides/gibt-es-nicht/', 404], ['/de/compare/', 410]]) {
            const answer = await page.goto(SITE + address);
            assert.equal(answer.status(), status);
            assert.notEqual(await heading(page), 'Du bist anscheinend offline');
        }
        line.failing = '/de/catalog/';
        const answer = await page.goto(`${SITE}/de/catalog/`);
        line.failing = null;
        assert.equal(answer.status(), 500);
        assert.equal(await heading(page), 'Serverfehler');
    }],
    ['private areas get no help page and are not touched', async ({page}) => {
        cut();
        for (const address of ['/de/prompt-studio/', '/de/studio/', '/en/account/dashboard/', '/accounts/login/', '/de/newsletter/', '/admin/', '/ops/seo-check/']) {
            // In a tab of its own: the error page of the browser may arrive late.
            const tab = await page.context().newPage();
            await assert.rejects(tab.goto(SITE + address), address);
            await tab.close();
        }
        mend();
        await page.goto(`${SITE}/de/`);
        // A script asking for data gets the failure and no page.
        cut();
        assert.equal(await page.evaluate(() => fetch('/de/guides/').then(() => 'answer', () => 'failure')), 'failure');
        mend();
    }],
    ['only the two help pages are kept, whatever somebody does', async ({browser, page}) => {
        const expected = ['/de/offline/', '/en/offline/'];
        for (const address of ['/de/guides/', '/de/search/?q=geheim', '/de/prompt-studio/', '/de/newsletter/']) await page.goto(SITE + address);
        await page.fill('[name=email]', 'someone@example.test');
        await Promise.all([page.waitForNavigation(), page.click('main form button')]);
        const caches = await kept(page);
        assert.deepEqual(Object.values(caches), [expected]);
        assert.match(Object.keys(caches)[0], /^mentoroai-offline-[0-9a-f]{12}$/);
        const author = await signIn(browser, 'editor');
        await refuseCookies(author);
        await ready(author);
        for (const address of ['/de/', '/de/studio/', '/de/studio/content/', '/de/guides/']) await author.goto(BASE + address);
        assert.deepEqual(Object.values(await kept(author)), [expected]);
        const text = await author.evaluate(async () => {
            const cache = await window.caches.open((await window.caches.keys())[0]);
            return Promise.all((await cache.keys()).map(async key => (await cache.match(key)).text())).then(parts => parts.join());
        });
        assert(!/csrf|editor@|sessionid/i.test(text));
        await author.context().close();
    }],
    ['a new version replaces the old one and leaves the caches of others alone', async ({page}) => {
        await page.goto(`${SITE}/de/`);
        const [before] = Object.keys(await kept(page));
        await page.evaluate(() => caches.open('somebody-else'));
        line.worker = script => script.replace(/"version": "[0-9a-f]+"/, '"version": "000000000000"');
        await page.evaluate(() => navigator.serviceWorker.ready.then(registration => registration.update()));
        await until(async () => !(await names(page)).includes(before), 'the old version is still there');
        assert.deepEqual(await kept(page), {'mentoroai-offline-000000000000': ['/de/offline/', '/en/offline/'], 'somebody-else': []});
        cut();
        await page.goto(`${SITE}/en/about/`);
        assert.equal(await heading(page), 'You seem to be offline');
        mend();
        line.worker = null;
        await page.goto(`${SITE}/de/`);
        await page.evaluate(() => caches.delete('somebody-else'));
    }],
    ['the help page fits a narrow screen with large text and can be read in both colours', async ({page}) => {
        cut();
        await page.setViewportSize({width: 320, height: 640});
        for (const theme of ['light', 'dark']) {
            await page.goto(`${SITE}/de/legal/privacy/`);
            await page.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
            await page.reload();
            assert.equal(await heading(page), 'Du bist anscheinend offline');
            for (const part of ['h1', 'a.main', 'a:not(.main)']) assert(await contrast(page, part) >= 4.5, `${theme} ${part}`);
            await page.addStyleTag({content: 'html { font-size: 200%; }'});
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), theme);
        }
        mend();
        await page.setViewportSize({width: 1280, height: 900});
    }],
    ['without service workers the site works as before', async ({browser}) => {
        const context = await browser.newContext({locale: 'de-DE'});
        await context.addInitScript(() => { delete Navigator.prototype.serviceWorker; });
        const page = await context.newPage();
        const problems = [];
        page.on('pageerror', error => problems.push(error.message));
        await page.goto(`${SITE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        assert.equal(await page.evaluate(() => 'serviceWorker' in navigator), false);
        assert(await page.isVisible('.reading-switch'));
        assert.deepEqual(problems, []);
        await context.close();
    }],
    ['switched off, it removes itself and what it kept', async ({page}) => {
        // The script as DJANGO_OFFLINE_HELP=0 delivers it.
        const template = fs.readFileSync(path.join(__dirname, '../templates/service-worker.js'), 'utf8');
        const [on, off] = template.split('{% else %}');
        line.worker = () => /const PREFIX = .*/.exec(on)[0] + off.split('{% endif %}')[0];
        await page.goto(`${SITE}/de/`);
        // The visit alone may have been enough: then there is nothing left to update, which Firefox reports as an error.
        // Whether everything is gone is checked below.
        await page.evaluate(() => navigator.serviceWorker.getRegistration().then(registration => registration?.update()).catch(() => {}));
        await until(async () => !(await names(page)).length, 'something is still kept');
        await until(() => page.evaluate(async () => !(await navigator.serviceWorker.getRegistrations()).length), 'the worker is still there');
        line.worker = null;
    }],
];

(async () => {
    await new Promise(done => proxy.listen(PORT, done));
    const browser = await launch();
    const page = await visit(browser);
    await page.click('#klaro .cm-btn-decline');
    const failed = await play(flows, {browser, page}, [page]);
    await browser.close();
    proxy.close();
    proxy.closeAllConnections();
    process.exit(failed);
})();
