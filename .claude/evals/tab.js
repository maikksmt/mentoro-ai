// A signed-in browser tab for the evaluations. Stands in for the person's Chrome:
// "eval" does what the JavaScript tool of Claude in Chrome does, in a tab that stays open.
//   node .claude/evals/tab.js open  <name> <base address> <account>   sign in, keep the tab
//   node .claude/evals/tab.js goto  <name> <path or address>
//   node .claude/evals/tab.js eval  <name> <file.js | ->              prints the result, awaits promises
//   node .claude/evals/tab.js text  <name>                            visible text of the page
//   node .claude/evals/tab.js click <name> <button or link text>      confirms dialogs of the page
//   node .claude/evals/tab.js shot  <name> <file.png>
//   node .claude/evals/tab.js close <name>
const {chromium} = require('playwright');
const {spawn} = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const [command, name, ...rest] = process.argv.slice(2);
const home = path.join(os.tmpdir(), 'mentoro-eval-tabs');
const note = path.join(home, `${name}.json`);
const local = address => /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/.test(address);

async function main() {
    fs.mkdirSync(home, {recursive: true});
    if (command === 'open') {
        const [base, account] = rest;
        if (!local(base)) throw new Error('Only a local test Studio may be opened.');
        const profile = fs.mkdtempSync(path.join(home, 'profile-'));
        const child = spawn(chromium.executablePath(), ['--headless', '--no-sandbox', '--remote-debugging-port=0',
            `--user-data-dir=${profile}`, 'about:blank'], {detached: true, stdio: 'ignore'});
        child.unref();
        const portFile = path.join(profile, 'DevToolsActivePort');
        for (let n = 0; n < 100 && !fs.existsSync(portFile); n += 1) await new Promise(done => setTimeout(done, 100));
        const port = fs.readFileSync(portFile, 'utf8').split('\n')[0];
        fs.writeFileSync(note, JSON.stringify({port, pid: child.pid, profile, base}));
    }
    const tab = JSON.parse(fs.readFileSync(note, 'utf8'));
    if (command === 'close') {
        process.kill(tab.pid);
        fs.unlinkSync(note);
        return;
    }
    const browser = await chromium.connectOverCDP(`http://127.0.0.1:${tab.port}`);
    const page = browser.contexts()[0].pages()[0];
    page.setDefaultTimeout(15000);
    if (command === 'open') {
        await page.goto(`${tab.base}/accounts/login/`);
        await page.click('#klaro .cm-btn-decline'); // nothing behind the consent dialog can be used
        await page.fill('[name=login]', `${rest[1]}@example.test`);
        await page.fill('[name=password]', 'studio-test-1');
        await Promise.all([page.waitForNavigation(), page.press('[name=password]', 'Enter')]);
        await page.goto(`${tab.base}/de/studio/`);
        console.log(page.url());
    } else if (command === 'goto') {
        const address = new URL(rest[0], tab.base).href;
        if (!local(address)) throw new Error('This tab only opens the local test Studio.');
        const response = await page.goto(address);
        console.log(response.status(), page.url());
    } else if (command === 'eval') {
        const code = fs.readFileSync(rest[0] === '-' ? 0 : rest[0], 'utf8');
        // Indirect eval: declarations stay in the page, as in the console.
        const result = await page.evaluate(source => (0, eval)(source), code);
        console.log(typeof result === 'string' ? result : JSON.stringify(result, null, 1));
    } else if (command === 'text') {
        console.log(page.url() + '\n' + await page.innerText('body'));
    } else if (command === 'click') {
        await page.locator('button:visible, a:visible').filter({hasText: rest[0]}).first().click();
        await page.waitForTimeout(800);
        const confirm = page.locator('dialog[open] button.btn-primary, dialog[open] [data-confirm-ok]').first();
        if (await confirm.count()) await confirm.click();
        await page.waitForTimeout(1500);
        console.log(page.url());
    } else if (command === 'shot') {
        await page.screenshot({path: rest[0], fullPage: true});
    }
    await browser.close(); // only disconnects
}
main().then(() => process.exit(0), error => { console.error(error.message); process.exit(1); });
