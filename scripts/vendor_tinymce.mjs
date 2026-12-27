// Copies the parts of TinyMCE the Studio uses from node_modules to
// static/tinymce. The version comes from package.json, so `npm audit` and
// update tools see the editor that is really delivered.
//   npm run vendor             copy
//   npm run vendor -- --check  only compare; fails when something differs
// langs/ is not touched: TinyMCE's npm package has no translations.
import {cpSync, existsSync, readFileSync, readdirSync, rmSync} from 'node:fs';
import {dirname, join, relative} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const source = join(root, 'node_modules/tinymce');
const target = join(root, 'static/tinymce');

// The same list as in static/js/studio-editor.js.
const plugins = readFileSync(join(root, 'static/js/studio-editor.js'), 'utf8')
    .match(/plugins: ([^:]*?),\n/)[1].match(/[a-z]+/g);
const skin = name => ['skin.min.css', 'content.min.css'].map(file => `skins/ui/${name}/${file}`);
const files = [
    'tinymce.min.js', 'license.md', 'notices.txt',
    'icons/default/icons.min.js', 'models/dom/model.min.js', 'themes/silver/theme.min.js',
    ...skin('oxide'), ...skin('oxide-dark'),
    ...plugins.map(name => `plugins/${name}/plugin.min.js`),
    'plugins/emoticons/js/emojis.min.js',
].sort();

const present = existsSync(target)
    ? readdirSync(target, {recursive: true, withFileTypes: true}).filter(entry => entry.isFile())
        .map(entry => relative(target, join(entry.parentPath, entry.name)).replaceAll('\\', '/'))
        .filter(name => !name.startsWith('langs/'))
    : [];
const surplus = present.filter(name => !files.includes(name));

if (process.argv.includes('--check')) {
    const wrong = files.filter(name => !present.includes(name)
        || !readFileSync(join(source, name)).equals(readFileSync(join(target, name))));
    if (wrong.length || surplus.length) {
        console.error(`static/tinymce differs from node_modules/tinymce. Run "npm run vendor".\n${[...wrong, ...surplus].join('\n')}`);
        process.exit(1);
    }
    console.log(`static/tinymce matches the npm package (${files.length} files).`);
} else {
    surplus.forEach(name => rmSync(join(target, name)));
    files.forEach(name => cpSync(join(source, name), join(target, name)));
    console.log(`Copied ${files.length} files to static/tinymce.`);
}
