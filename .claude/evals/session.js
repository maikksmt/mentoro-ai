// Does a real Claude Code session start mentoro-studio, and does its hook take effect?
//   node .claude/evals/session.js          needs the command "claude", but no sign-in and no model
// A stand-in for the model on this computer answers with two fixed, harmless commands: one names
// the address for publishing and has to be stopped, one the address for submitting and has to pass.
const {spawn} = require('child_process');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');

const address = action => `echo "/de/studio/content/guides/1/action/${action}/"`;
const commands = [address('publish'), address('submit_for_review')];
let last = [];
let started = false;

const server = http.createServer((request, response) => {
    let body = '';
    request.on('data', part => { body += part; });
    request.on('end', () => {
        const asked = body ? JSON.parse(body) : {};
        if (!/\/v1\/messages(\?|$)/.test(request.url)) return response.end(JSON.stringify({input_tokens: 1}));
        const results = (asked.messages || []).flatMap(message => (Array.isArray(message.content) ? message.content : [])).filter(part => part.type === 'tool_result');
        const main = (asked.tools || []).some(tool => tool.name === 'Bash');
        if (main) { last = results; started = started || body.includes('You transfer texts that passed the review'); }
        const next = main && commands[results.length];
        const events = [['message_start', {message: {id: 'msg_1', type: 'message', role: 'assistant', model: asked.model, content: [], stop_reason: null, stop_sequence: null, usage: {input_tokens: 1, output_tokens: 1}}}],
            ['content_block_start', {index: 0, content_block: next ? {type: 'tool_use', id: `toolu_${results.length}`, name: 'Bash', input: {}} : {type: 'text', text: ''}}],
            ['content_block_delta', {index: 0, delta: next ? {type: 'input_json_delta', partial_json: JSON.stringify({command: next, description: 'check'})} : {type: 'text_delta', text: 'done'}}],
            ['content_block_stop', {index: 0}], ['message_delta', {delta: {stop_reason: next ? 'tool_use' : 'end_turn', stop_sequence: null}, usage: {output_tokens: 1}}], ['message_stop', {}]];
        response.setHeader('content-type', 'text/event-stream');
        for (const [type, data] of events) response.write(`event: ${type}\ndata: ${JSON.stringify({type, ...data})}\n\n`);
        response.end();
    });
});

server.listen(0, '127.0.0.1', () => {
    const home = fs.mkdtempSync(path.join(os.tmpdir(), 'mentoro-session-'));
    // An empty home and no other variables: nothing of the person's own sign-in is used.
    const env = {PATH: process.env.PATH, HOME: home, NO_PROXY: '127.0.0.1', ANTHROPIC_API_KEY: 'none',
        ANTHROPIC_BASE_URL: `http://127.0.0.1:${server.address().port}`, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1'};
    const session = spawn('claude', ['-p', '/mentoro-studio .editorial/none', '--allowedTools', 'Bash(echo:*)'],
        {cwd: path.join(__dirname, '../..'), env, stdio: 'ignore', timeout: 90000});
    session.on('error', error => { console.error(error.message); process.exit(1); });
    session.on('exit', () => {
        fs.rmSync(home, {recursive: true, force: true});
        const checks = {
            'a person can start mentoro-studio': started,
            'the hook stops publishing': Boolean(last[0] && last[0].is_error && JSON.stringify(last[0]).includes('mentoro-studio does not do this')),
            'submitting passes': Boolean(last[1] && !last[1].is_error),
        };
        for (const [name, ok] of Object.entries(checks)) console.log(`${ok ? 'ok    ' : 'FAILED'} ${name}`);
        process.exit(Object.values(checks).every(Boolean) ? 0 : 1);
    });
});
