// 화면 코드(web/src/app.js)를 브라우저 없이 돌려 본다: 화면을 그리는 부분은 흉내만 내고, 계산하는 함수들을 실제 코드 그대로 시험한다.
//   node tests/js/run_screen.js < 식.js     → 식의 값을 JSON 으로 출력
// 식에서는 app.js 안의 이름(readWishes, suggestDishes, spiceOf …)을 그대로 쓸 수 있다. 약속(Promise)을 돌려주면 기다린다.
const fs = require('fs'), path = require('path'), vm = require('vm');
const src = path.join(__dirname, '..', '..', 'web', 'src');
const langs = ['ko', 'en', 'ja', 'zh-Hans', 'zh-Hant', 'vi', 'th', 'id'];
const i18n = Object.fromEntries(langs.map(l => [l, JSON.parse(fs.readFileSync(path.join(src, 'i18n', l + '.json'), 'utf8'))]));
const element = () => new Proxy({ style: { setProperty() {} }, classList: { add() {}, remove() {} }, innerHTML: '', value: '', textContent: '', scrollTop: 0 }, { get: (o, k) => (k in o ? o[k] : () => {}), set: (o, k, v) => { o[k] = v; return true; } }); // 화면 요소 흉내: 값은 받아 두고, 나머지 동작은 아무 일도 하지 않는다
const win = {
  I18N: i18n, PHOTO_BIBIMBAP: '', ART_HOSTS: '', console, clearTimeout, setTimeout: (f, ms) => setTimeout(f, Math.min(ms || 0, 5)), // 기다림(답변 지연, 알림 닫기)은 줄인다
  Promise, JSON, Math, Map, Set, Number, String, Object, Array, RegExp, Error, Date,
  navigator: { languages: ['en-US'] }, location: { protocol: 'file:' }, localStorage: { getItem: () => null, setItem() {} },
  document: { getElementById: element, querySelector: () => null, querySelectorAll: () => [], createElement: element, documentElement: element(), body: element(), title: '' },
  addEventListener() {}, requestAnimationFrame: f => f(),
};
win.window = win.self = win.top = win.parent = win;
const expression = fs.readFileSync(0, 'utf8');
const code = fs.readFileSync(path.join(src, 'app.js'), 'utf8') + '\n;globalThis.__result = (async () => (' + expression + '\n))();';
vm.createContext(win);
vm.runInContext(code, win, { filename: 'app.js' });
win.__result.then(value => process.stdout.write(JSON.stringify(value === undefined ? null : value)), error => { console.error(String((error && error.stack) || error)); process.exit(1); });
