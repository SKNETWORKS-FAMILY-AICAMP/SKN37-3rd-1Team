'use strict';
/* TableMate AI 화면.
 * 이 파일은 tools/build_web.py 가 web/index.html 안에 넣는다. 그때 앞에 두 값이 함께 들어간다.
 *   I18N           : { 언어코드: { 문구키: 문구 } }   (web/src/i18n/*.json)
 *   PHOTO_BIBIMBAP : 샘플 사진 (data URL)
 *   ART_HOSTS      : 맞이하는 두 사람 그림 (data URL, web/src/hosts.webp)
 * 같은 파일이 세 가지로 열린다.
 *   1. Streamlit 앱(streamlit run app.py) 안에서      → 요청을 Streamlit 에 넘겨 파이썬이 처리한다 (BRIDGE)
 *   2. 화면 서버(python -m menuvision.server)에서     → 서버 주소(api/…)를 부른다
 *   3. 파일을 바로 열거나 서버가 없을 때              → 샘플 데이터로 동작한다 (데모 모드)
 */

// ── 언어 ─────────────────────────────────────────────────────
const LANGS = [['ko', '한국어'], ['en', 'English'], ['ja', '日本語'], ['zh-Hans', '简体中文'], ['zh-Hant', '繁體中文'], ['vi', 'Tiếng Việt'], ['th', 'ไทย'], ['id', 'Bahasa Indonesia']];
const BASE_LANG = 'ko'; // 기준 언어: 다른 언어에 문구가 없으면 한국어를 보여 준다
const DATA_LANG = { ko: 'ko', en: 'en', ja: 'ja', 'zh-Hans': 'zh_s', 'zh-Hant': 'zh_t' }; // 서버 자료가 가진 언어
const i18nMissing = new Set(); window.__i18nMissing = i18nMissing;

function detectLanguage() {
  for (const raw of navigator.languages || [navigator.language || '']) {
    const l = String(raw).toLowerCase();
    if (l.startsWith('ko')) return 'ko';
    if (l.startsWith('ja')) return 'ja';
    if (/^zh-(tw|hk|mo|hant)/.test(l)) return 'zh-Hant';
    if (l.startsWith('zh')) return 'zh-Hans';
    if (l.startsWith('vi')) return 'vi';
    if (l.startsWith('th')) return 'th';
    if (l.startsWith('id') || l.startsWith('in')) return 'id';
    if (l.startsWith('en')) return 'en';
  }
  return BASE_LANG;
}
function t(key, vars) {
  let s = I18N[userProfile.language] && I18N[userProfile.language][key];
  if (s == null) { i18nMissing.add(userProfile.language + ':' + key); s = I18N[BASE_LANG][key]; }
  if (s == null) s = key;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] == null ? m : vars[k])) : s;
}
const hasText = key => I18N[BASE_LANG][key] != null;

// ── 작은 도구 ────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const esc = x => String(x == null ? '' : x).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const koName = m => (m && m.ko && m.ko !== title(m) ? `<small lang="ko">${esc(m.ko)}</small>` : ''); // 원래 한글 이름 (화면 언어의 이름과 같으면 생략)
const money = n => (n == null ? t('price.unknown') : '₩' + Number(n).toLocaleString('en-US'));
const uid = () => 'm' + Math.random().toString(36).slice(2, 12);
const icons = { home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v10h13V10"/><path d="M10 20v-6h4v6"/>', bowl: '<path d="M3 11h18a9 9 0 0 1-18 0Z"/><path d="M8 21h8"/><path d="M9.5 7.5c0-1.5 1.5-1.5 1.5-3M13.5 7.5c0-1.5 1.5-1.5 1.5-3"/>', search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', explore: '<circle cx="12" cy="12" r="9"/><path d="m15 9-2 4-4 2 2-4z"/>', chat: '<path d="M21 11a8 8 0 0 1-8 8H5l1-4a8 8 0 1 1 15-4Z"/>', cart: '<path d="M3 4h2l3 12h11l2-9H6"/><circle cx="9" cy="20" r="1"/><circle cx="18" cy="20" r="1"/>', guide: '<path d="M12 5v15M3 5c4-2 7-1 9 1 2-2 5-3 9-1v14c-4-2-7-1-9 1-2-2-5-3-9-1Z"/>', settings: '<circle cx="12" cy="12" r="3"/><path d="m9 3-1 3-3 1-2 4 2 2v4l4 2 3-1 3 1 4-2v-4l2-2-2-4-3-1-1-3z"/>', camera: '<rect x="3" y="6" width="18" height="15" rx="3"/><circle cx="12" cy="13" r="4"/><path d="m8 6 2-3h4l2 3"/>', spark: '<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z"/>' };
const icon = n => `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[n] || icons.spark}</svg>`;
const btn = (label, action, cls = '') => `<button class="${cls}" onclick="${action}">${esc(label)}</button>`;

// ── 샘플(데모) 요리: 이름·설명 등 글은 I18N 의 dish.<id>.* 에 있다 ──
// [id, 메뉴판 표기, 가격, 종류, 매운 정도, 재료, 맛, 소스, 반찬]
const DEMO = [
  ['bibimbap', '비빔밥', 9000, 'rice', 1, ['rice', 'vegetables', 'egg', 'beef', 'sesame', 'soy'], 'savory', 'gochujang', 'kimchi'],
  ['dolsot', '돌솥비빔밥', 11000, 'rice', 1, ['rice', 'vegetables', 'egg', 'beef', 'sesame', 'soy'], 'savory', 'gochujang', 'kimchi'],
  ['bulgogi', '불고기', 12000, 'meat', 0, ['beef', 'soy', 'sesame', 'garlic', 'sugar', 'wheat'], 'sweet', 'soyMarinade', 'rice'],
  ['kimchi', '김치찌개', 8000, 'stew', 2, ['kimchi', 'pork', 'soy', 'fish', 'tofu', 'chili'], 'sour', 'chili', 'rice'],
  ['doenjang', '된장찌개', 8000, 'stew', 1, ['soy', 'tofu', 'vegetables', 'fish', 'shellfish', 'wheat'], 'salty', 'doenjang', 'rice'],
  ['jeyuk', '제육볶음', 10000, 'meat', 3, ['pork', 'soy', 'sesame', 'wheat', 'chili'], 'spicy', 'gochujang', 'rice'],
  ['samgyeopsal', '삼겹살', 16000, 'meat', 0, ['pork', 'sesame', 'soy'], 'savory', 'ssamjang', 'lettuce'],
  ['tteok', '떡볶이', 6000, 'snack', 3, ['rice', 'chili', 'fish', 'soy', 'wheat'], 'spicy', 'gochujang', 'fishCake'],
  ['japchae', '잡채', 8000, 'noodles', 0, ['glassNoodles', 'vegetables', 'beef', 'soy', 'sesame', 'wheat'], 'sweet', 'soySauce', 'kimchi'],
  ['pajeon', '해물파전', 13000, 'snack', 0, ['wheat', 'egg', 'shellfish', 'fish', 'scallions', 'soy'], 'savory', 'soyDip', 'pickles'],
];
const demoDishes = Object.fromEntries(DEMO.map(r => [r[0], { src: 'demo', id: r[0], ko: r[1], price: r[2], category: r[3], spice: r[4], ingredients: r[5], taste: r[6], sauce: r[7], side: r[8] }]));

// ── 사용자 설정에 쓰는 항목 ──────────────────────────────────
const ALLERGIES = ['peanut', 'milk', 'egg', 'soy', 'wheat', 'buckwheat', 'shellfish', 'fish', 'treenut', 'sesame'];
const DIETS = ['vegetarian', 'vegan', 'noPork', 'noBeef', 'halal'];
const TASTES = ['sweet', 'salty', 'savory', 'sour', 'spicy'];
const QUICK_REQUESTS = ['sauceSide', 'lessSpicy', 'notSpicy', 'noPork', 'noPeanut', 'takeout'];

// 직원에게 보여 주는 한국어 (언어 설정과 무관하게 항상 한국어)
const KO_NAME = { peanut: '땅콩', milk: '우유', egg: '달걀', soy: '대두(콩)', wheat: '밀', buckwheat: '메밀', shellfish: '갑각류와 조개류', fish: '생선', treenut: '견과류', sesame: '참깨', vegetarian: '고기와 해산물', vegan: '동물성 식재료', noPork: '돼지고기', noBeef: '소고기', halal: '할랄 인증 여부와 돼지고기·알코올 사용 여부' };
const KO_REQUEST = { sauceSide: '소스는 따로 주세요.', lessSpicy: '덜 맵게 해 주세요.', notSpicy: '맵지 않게 해 주세요.', noPork: '돼지고기는 빼 주세요.', noPeanut: '땅콩은 빼 주세요.', takeout: '포장해 주세요.' };
const KO_COUNT = ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열'];

// 샘플 요리의 재료(영문 키) 기준 주의 규칙
const MEATS = ['pork', 'beef', 'chicken'], SEAFOOD = ['fish', 'shellfish', 'shrimp', 'crab', 'clam', 'oyster', 'abalone', 'mussel', 'squid', 'mackerel'];
const KEY_RULES = { peanut: ['peanut'], milk: ['milk'], egg: ['egg'], soy: ['soy', 'tofu'], wheat: ['wheat'], buckwheat: ['buckwheat'], shellfish: ['shellfish', 'shrimp', 'crab', 'clam', 'oyster', 'abalone', 'mussel', 'squid'], fish: ['fish', 'mackerel'], treenut: ['walnut'], sesame: ['sesame'], vegetarian: [...MEATS, ...SEAFOOD], vegan: [...MEATS, ...SEAFOOD, 'egg', 'milk'], noPork: ['pork'], noBeef: ['beef'], halal: ['pork'] };

// 서버 자료의 재료(한국어 낱말) 기준 주의 규칙. not 에 있는 말은 먼저 지우고 찾는다 (메밀 속의 '밀' 등).
const K = {
  pork: ['돼지', '삼겹', '오겹', '햄', '소시지', '쏘세지', '스팸', '순대', '베이컨', '족발', '보쌈', '목살', '항정', '가브리살', '갈매기살', '오돌뼈', '갈비', '곱창', '막창', '대창', '내장'],
  beef: ['쇠고기', '소고기', '한우', '차돌', '우삼겹', '소머리', '사골', '도가니', '등심', '안창살', '토시살', '양지', '채끝', '치마살', '소염통', '소양', '소콩팥', '불고기', '육회', '선지', '갈비', '곱창', '막창', '대창', '내장'],
  chicken: ['닭', '오골계', '치킨'],
  meat: ['오리', '양고기', '양갈비', '염소', '개고기', '메추리', '고기', '수육', '완자', '육수'],
  fish: ['생선', '어패류', '어묵', '오뎅', '참치', '황태', '명태', '동태', '북어', '코다리', '먹태', '노가리', '멸치', '고등어', '연어', '대구', '홍어', '광어', '농어', '숭어', '복어', '꽁치', '갈치', '가오리', '우럭', '쥐치', '쥐포', '민어', '삼치', '임연수', '장어', '참돔', '청어', '방어', '가자미', '병어', '굴비', '열빙어', '도다리', '아귀', '날치', '곤이', '연육', '가쓰오부시', '해산물', '해물'],
  shell: ['새우', '게', '조개', '어패류', '꽃게', '대게', '굴', '전복', '홍합', '바지락', '가리비', '꼬막', '오징어', '낙지', '문어', '주꾸미', '쭈꾸미', '한치', '골뱅이', '소라', '랍스터', '바닷가재', '관자', '멍게', '해삼', '개불', '미더덕', '다슬기', '해산물', '해물'],
  egg: ['계란', '달걀', '메추리알', '마요네즈'],
  milk: ['우유', '치즈', '버터', '크림', '요거트'],
  alcohol: ['알코올', '소주', '맥주', '와인', '막걸리'],
};
const KO_RULES = {
  peanut: { has: ['땅콩'] }, milk: { has: K.milk }, egg: { has: K.egg },
  soy: { has: ['콩', '대두', '두부', '두유', '콩나물', '된장', '간장', '청국장', '춘장', '고추장', '쌈장'], not: ['콩팥'] },
  wheat: { has: ['밀', '밀가루', '면', '수제비', '빵', '바게트', '튀김', '만두', '국수', '우동', '짜장', '짬뽕', '돈가스', '돈까스'], not: ['메밀', '당면', '쌀면'] },
  buckwheat: { has: ['메밀', '막국수'] },
  shellfish: { has: K.shell, not: ['굴비'] }, fish: { has: K.fish },
  treenut: { has: ['호두', '잣', '견과', '은행', '아몬드'] }, sesame: { has: ['깨', '참깨', '깨소금', '참기름', '흑임자'], not: ['들깨'] },
  vegetarian: { has: [...K.pork, ...K.beef, ...K.chicken, ...K.meat, ...K.fish, ...K.shell], not: ['굴비'] },
  vegan: { has: [...K.pork, ...K.beef, ...K.chicken, ...K.meat, ...K.fish, ...K.shell, ...K.egg, ...K.milk], not: ['굴비'] },
  noPork: { has: K.pork }, noBeef: { has: K.beef }, halal: { has: [...K.pork, ...K.alcohol] },
};
// 자료의 알레르기 낱말(한국어) → 번역 문구 키
const FOOD_KEY = { '밀': 'wheat', '돼지고기': 'pork', '쇠고기': 'beef', '소고기': 'beef', '닭고기': 'chicken', '계란': 'egg', '달걀': 'egg', '우유': 'milk', '콩': 'soy', '새우': 'shrimp', '오징어': 'squid', '메밀': 'buckwheat', '조개': 'clam', '전복': 'abalone', '굴': 'oyster', '고등어': 'mackerel', '게': 'crab', '복숭아': 'peach', '토마토': 'tomato', '땅콩': 'peanut', '홍합': 'mussel', '호두': 'walnut', '쌀': 'rice', '김치': 'kimchi', '두부': 'tofu', '채소': 'vegetables', '야채': 'vegetables', '마늘': 'garlic', '설탕': 'sugar', '참깨': 'sesame', '생선': 'fish', '고추': 'chili', '파': 'scallions', '당면': 'glassNoodles' };

// 서버 자료의 분류(한국어) → 화면의 종류 키 (cat.*)
const CAT_KO = { '밥': 'rice', '죽': 'porridge', '면': 'noodles', '국': 'soup', '탕': 'soup', '찌개': 'stew', '전골': 'hotpot', '찜': 'steamed', '볶음': 'stirfry', '조림': 'braised', '구이': 'grilled', '적·산적': 'grilled', '구이/적': 'grilled', '전': 'pancake', '튀김': 'fried', '회': 'raw', '김치': 'kimchi', '만두': 'dumpling', '만두/떡국': 'dumpling', '떡': 'ricecake', '한과': 'sweets', '음청류': 'drink', '숙채': 'vegetable', '생채': 'vegetable', '생채/숙채': 'vegetable', '장': 'sauce', '장아찌': 'pickle', '젓갈': 'saltedSeafood', '상차림': 'table', '분식': 'snack' };
const catKey = raw => { const ko = String(raw || '').split(' [')[0].trim(); return ko ? (CAT_KO[ko] || 'other') : ''; };
const EMOJI = { rice: '🍚', noodles: '🍜', soup: '🍲', stew: '🍲', hotpot: '🫕', steamed: '🍲', braised: '🥘', porridge: '🥣', meat: '🥩', grilled: '🥩', stirfry: '🍳', snack: '🥢', pancake: '🥞', fried: '🍤', dumpling: '🥟', raw: '🐟', kimchi: '🥬', vegetable: '🥗', pickle: '🥒', sauce: '🫙', saltedSeafood: '🦐', ricecake: '🍡', sweets: '🍘', drink: '🍵', table: '🍱', other: '🍽️' };
const CAT_ORDER = ['rice', 'noodles', 'soup', 'stew', 'hotpot', 'grilled', 'meat', 'stirfry', 'steamed', 'braised', 'pancake', 'fried', 'snack', 'dumpling', 'raw', 'porridge', 'kimchi', 'vegetable', 'sauce', 'pickle', 'saltedSeafood', 'ricecake', 'sweets', 'drink', 'table', 'other'];

// ── 상태 ─────────────────────────────────────────────────────
const STORE = 'tablemate-v2';
const defaults = { language: null, culture: '', allergies: [], diet: [], tastes: [], spice: 2, done: false };
let saved = {}; try { saved = JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { saved = {}; }
let userProfile = { ...defaults, ...(saved.userProfile || {}) };
if (!LANGS.some(l => l[0] === userProfile.language)) userProfile.language = detectLanguage();
let scannedMenu = saved.scannedMenu || [], cartItems = saved.cartItems || [], orderedItems = saved.orderedItems || [], chatMessages = saved.chatMessages || [];
let backendOrder = '', backendOrderKey = '', orderLoading = false; // 서버(Order Node)가 만든 주문문과, 그것을 만든 재료(orderKey)
let budget = saved.budget || 30000, orderNote = saved.orderNote || '', scanInfo = saved.scanInfo || { live: false, warnings: [] };
let selectedFood = null, currentView = userProfile.done ? 'explore' : 'settings', people = 2, preview = '', file = null, busy = false, chatBusy = false;
let search = '', category = 'All', spiceFilter = 'All', dietFilter = false, navStack = [], scanError = '', pendingConfirm = null, recs = [];
// 분류별 한식(사진 없이 고르기)에서 불러온 요리. 장바구니·상세는 스캔한 메뉴와 똑같이 menu(id) 로 찾는다.
let catalogItems = saved.catalogItems || {}, dishFilter = null, dishQuery = '';
const CATALOG = { groups: null, state: 'idle', lists: new Map(), pool: null };
const API = { live: false, engine: '', chat: false, message: '', maxSide: 1600, dishes: 0 };

let storageWarned = false;
function keptCatalogItems() { // 장바구니와 대화에서 쓰고 있는 요리만 저장한다
  const ids = new Set(cartItems.map(c => c.id)); for (const msg of chatMessages) { for (const id of msg.ids || []) ids.add(id); if (msg.ref && msg.ref.menu) ids.add(msg.ref.menu); }
  return Object.fromEntries(Object.entries(catalogItems).filter(([id]) => ids.has(id)));
}
function save() {
  try { localStorage.setItem(STORE, JSON.stringify({ userProfile, scannedMenu, cartItems, orderedItems, chatMessages, budget, orderNote, scanInfo, catalogItems: keptCatalogItems() })); }
  catch (e) { if (!storageWarned) { storageWarned = true; toast(t('storage.unavailable')); } } // 저장이 막힌 곳(미리보기 등)에서는 한 번만 알리고 계속 동작한다
}
function toast(s) { const old = document.querySelector('.toast'); if (old) old.remove(); const e = document.createElement('div'); e.className = 'toast'; e.setAttribute('role', 'status'); e.textContent = s; document.body.append(e); setTimeout(() => e.remove(), 2400); }
function go(v, isBack = false) { if (!isBack && currentView !== v) navStack.push(currentView); currentView = v; render(); $('main').scrollTop = 0; }
function back() { go(navStack.pop() || 'explore', true); }
function goHome() { navStack = []; go('explore', true); }
function modal(html) { $('layer').innerHTML = `<div class="overlay" onclick="if(event.target===this)closeModal()"><section class="modal" role="dialog" aria-modal="true">${html}</section></div>`; }
function closeModal() { $('layer').innerHTML = ''; pendingConfirm = null; }
function askConfirm(message, onYes) { modal(`<p>${esc(message)}</p><div class="two">${btn(t('common.cancel'), 'closeModal()', 'ghost')}${btn(t('common.ok'), 'confirmYes()')}</div>`); pendingConfirm = onYes; }
function confirmYes() { const fn = pendingConfirm; closeModal(); if (fn) fn(); }

// ── 요리 정보: 샘플 요리와 서버가 찾은 요리를 같은 모양으로 다룬다 ──
const menu = id => scannedMenu.find(m => m.id === id) || catalogItems[id];
/** 서버가 준 사진 정보. 주소가 photos/ 아래의 것일 때만 쓴다 (다른 곳의 그림을 불러오지 않는다). */
function usablePhoto(p) {
  if (!p || typeof p.url !== 'string' || !/^photos\/[^?#]+\.(jpe?g|png|webp)$/i.test(p.url) || p.url.includes('..')) return null;
  return { url: p.url, source: ['mine', 'recipe', 'kto', 'wikimedia'].includes(p.source) ? p.source : 'wikimedia', author: String(p.author || ''), license: String(p.license || ''), page: /^https?:\/\//.test(p.page || '') ? p.page : '' };
}
function liveDish(c) { return { src: 'live', id: 'live:' + c.name_ko, ko: c.name_ko, names: c.names || {}, nameSource: c.name_source, roman: c.roman, category: catKey(c.category), desc: c.desc || {}, ingredients: c.ingredients || [], allergens: c.allergens || [], observations: c.observations || 0, spice: liveSpice(c.spicy_levels), relation: c.relation, photo: usablePhoto(c.photo) }; }
function liveSpice(levels) { const keys = Object.keys(levels || {}).map(Number).filter(n => n >= 1 && n <= 3); return keys.length ? Math.max(...keys) : null; }
/** 메뉴 한 줄에 해당하는 요리들 (조합 메뉴는 여러 개, 확인 전이거나 자료에 없으면 빈 목록) */
function dishesOf(m) {
  if (!m) return [];
  if (!m.live) return demoDishes[m.foodId] ? [demoDishes[m.foodId]] : [];
  return (m.parts || []).filter(p => p.pick != null && p.pick >= 0 && p.candidates[p.pick]).map(p => liveDish(p.candidates[p.pick]));
}
const info = m => dishesOf(m)[0] || null;
const needsCheck = m => !!(m && m.live && (m.parts || []).some(p => p.candidates.length && p.pick == null));
function dName(d) {
  if (d.src === 'demo') return t('dish.' + d.id + '.name');
  const lang = userProfile.language;
  return d.names[DATA_LANG[lang]] || (lang === 'ko' ? d.ko : d.names.en) || d.ko;
}
function title(m) { const ds = dishesOf(m); return ds.length ? ds.map(dName).join(' + ') : (m ? m.ko : t('common.unknown')); }
/** 설명 글과, 사용자의 언어가 없어 영어로 대신했는지 */
function dDesc(d) {
  if (d.src === 'demo') return { text: t('dish.' + d.id + '.desc'), fallback: false };
  const own = d.desc[DATA_LANG[userProfile.language]];
  return own ? { text: own, fallback: false } : { text: d.desc.en || '', fallback: !!d.desc.en };
}
function foodLocal(ko, names) { // 서버 자료의 재료 낱말을 사용자의 언어로: 자료의 번역 → 화면 문구 → 영어
  const lang = userProfile.language;
  if (lang === 'ko') return ko;
  return (names && names[DATA_LANG[lang]]) || (FOOD_KEY[ko] && t('food.' + FOOD_KEY[ko])) || (names && names.en) || '';
}
function foodHTML(ko, names) { // 번역 옆에 한국어를 함께 보여 준다 (직원에게 가리켜 보일 수 있게)
  const local = foodLocal(ko, names);
  if (userProfile.language === 'ko') return esc(ko);
  return local ? `${esc(local)} <span lang="ko">(${esc(ko)})</span>` : `<span lang="ko">${esc(ko)}</span>`;
}
function dIngredients(d) { return d.src === 'demo' ? d.ingredients.map(k => t('food.' + k)) : d.ingredients.map(x => foodLocal(x.ko, x.names) || x.ko); }
const catLabel = d => (d.category ? t('cat.' + d.category) : '');
const dots = n => '●'.repeat(n) + '○'.repeat(3 - n);

const inText = h => h.length > 1 || h === '닭' || h === '햄'; // 설명 글에서 찾아도 되는 낱말 ('게'·'굴' 같은 한 글자는 '곱게'·'둥글게'에 걸린다)
function koMatches(rule, word) { let w = String(word); for (const n of rule.not || []) w = w.split(n).join(' '); return rule.has.some(h => w.includes(h)); }
/** 사용자가 고른 제한 중 이 메뉴에서 주의할 수 있는 것 (키 목록). '없음'은 안전하다는 뜻이 아니다. */
function conflicts(m, profile = userProfile) {
  const picked = [...profile.allergies, ...profile.diet], out = new Set();
  if (!m || !picked.length) return [];
  for (const d of dishesOf(m)) for (const key of picked) {
    if (d.src === 'demo') { if (d.ingredients.some(i => KEY_RULES[key].includes(i))) out.add(key); }
    else if ([...d.ingredients, ...d.allergens].some(x => koMatches(KO_RULES[key], x.ko))) out.add(key);
  }
  if (m.live) { // 재료 기록이 없어도 이름이나 설명 글에 드러나는 경우 (삼겹살, "돼지고기를 넣고 끓인…"). 글에서는 한 글자 낱말을 쓰지 않는다.
    const text = [m.ko, ...dishesOf(m).flatMap(d => [d.ko, d.desc.ko || ''])].join(' ');
    for (const key of picked) { const r = KO_RULES[key]; if (koMatches({ has: r.has.filter(inText), not: r.not }, text)) out.add(key); }
  }
  return [...out];
}
const prefLabel = key => t((ALLERGIES.includes(key) ? 'allergy.' : 'diet.') + key);

// 매운 정도: 자료에 기록이 있으면 그 숫자를 쓴다. 기록이 없으면 이름·설명·재료의 낱말로 '매울 수 있음'만 알린다.
const SPICY_TEXT = ['고추장', '고춧가루', '고추가루', '청양', '매운', '매콤', '얼큰', '칼칼', '맵게'];
const SPICY_NAME = ['짬뽕', '떡볶이', '불닭', '김치'];
const NOT_SPICY = /(고춧가루|고추장|고추)[^.,]{0,12}(않|없이|빼고|대신)/g; // "고춧가루를 넣지 않고" 같은 말은 빼고 본다
const dishText = d => d.ko + ' ' + (d.desc.ko || '') + ' ' + d.ingredients.map(x => x.ko).join(' ');
function maySpicy(d) {
  if (d.src === 'demo') return false; // 샘플 요리는 매운 정도가 적혀 있다
  const text = dishText(d);
  if (text.includes('맵지 않')) return false;
  const cleaned = text.replace(NOT_SPICY, ' ');
  return SPICY_TEXT.some(w => cleaned.includes(w)) || SPICY_NAME.some(w => d.ko.includes(w));
}
/** 요리들의 매운 정도. level: 기록된 숫자(없으면 null), may: 기록은 없지만 매울 수 있음 */
function spiceOfDishes(ds) { const levels = ds.map(d => d.spice).filter(x => x != null); return { level: levels.length ? Math.max(...levels) : null, may: !levels.length && ds.some(maySpicy) }; }
const spiceOf = m => spiceOfDishes(dishesOf(m));
/** 내 설정보다 매울 수 있는가. 기록이 없고 '매울 수 있음'이면, 매운 것을 못 먹거나 조금만 먹는 설정(0·1)에서 그렇다고 본다. */
const overSpice = (m, profile = userProfile) => { const s = spiceOf(m); return s.level != null ? s.level > profile.spice : s.may && profile.spice <= 1; };
function spiceHTMLFor(ds) {
  const s = spiceOfDishes(ds);
  if (s.level != null) return `<span class="spice"><span class="dots" aria-hidden="true">${dots(s.level)}</span> ${s.level}/3</span>${s.level > userProfile.spice ? ` <span class="chip warn">${esc(t('info.tooSpicy'))}</span>` : ''}`;
  return s.may ? `<span class="chip warn">${esc(t('info.maySpicy'))}</span>` : `<span class="muted">${esc(t('info.spiceUnknown'))}</span>`;
}
const spiceHTML = m => spiceHTMLFor(dishesOf(m));
/** 이 메뉴에서 기록·이름·설명에 보이는 알레르기 관련 재료 (사용자가 고르지 않은 것까지 모두) */
const allergenKeys = m => conflicts(m, { allergies: ALLERGIES, diet: [] });
function warning(m) {
  const c = conflicts(m), restricted = userProfile.allergies.length || userProfile.diet.length;
  if (c.length) return `<span class="chip warn">${esc(t('conflict.potential', { items: c.map(prefLabel).join(', ') }))}</span>`;
  if (!info(m) || restricted) return `<span class="chip warn">${esc(t('conflict.confirm'))}</span>`;
  return `<span class="chip">${esc(t('conflict.none'))}</span>`;
}
/** 주문할 때 보는 요리 정보: 매운 정도, 알레르기 관련 재료, 내 설정과 겹치는 것 */
function dishFacts(m) {
  if (!dishesOf(m).length) return '';
  const mine = new Set(userProfile.allergies), keys = allergenKeys(m);
  return `<div class="facts"><div><b>${esc(t('detail.spice'))}</b>${spiceHTML(m)}</div>
<div><b>${esc(t('info.allergens'))}</b>${keys.length ? keys.map(k => `<span class="chip ${mine.has(k) ? 'warn' : 'plain'}">${esc(t('allergy.' + k))}</span>`).join('') : `<span class="muted">${esc(t('detail.noAllergenRecord'))}</span>`}</div>
<div>${warning(m)}</div></div>`;
}
function restrictionKorean() {
  return [userProfile.allergies.length ? `${userProfile.allergies.map(x => KO_NAME[x]).join(', ')} 알레르기가 있습니다. 해당 재료나 기름 사용, 조리 도구를 통한 섞임이 있는지 확인해 주세요.` : '',
    userProfile.diet.length ? `${userProfile.diet.map(x => KO_NAME[x]).join(', ')} 관련 식이 제한이 있습니다. 재료와 조리 방법을 확인해 주세요.` : ''].filter(Boolean).join('\n');
}
const picFallback = d => `<div class="pic fallback" role="img" aria-label="${esc(t('a11y.foodImage', { name: d ? dName(d) : '' }))}">${(d && EMOJI[d.category]) || '🍚'}</div>`;
function pic(d) {
  if (d && d.src === 'demo' && d.id === 'bibimbap') return `<img class="pic" src="${PHOTO_BIBIMBAP}" alt="${esc(dName(d))}">`;
  if (d && d.photo) return `<img class="pic" src="${esc(d.photo.url)}" alt="${esc(dName(d))}" loading="lazy" data-emoji="${esc(EMOJI[d.category] || '🍚')}" onerror="picFailed(this)">`;
  return picFallback(d);
}
function picFailed(img) { // 사진을 불러오지 못하면 그릇 그림으로 바꾼다
  const box = document.createElement('div'); box.className = 'pic fallback'; box.setAttribute('role', 'img'); box.setAttribute('aria-label', img.alt); box.textContent = img.dataset.emoji || '🍚';
  img.replaceWith(box);
}
/** 사진 아래에 적는 출처: 어디에서, 누가, 어떤 조건으로. 사진은 참고용이라는 안내와 함께. */
function photoCredit(d) {
  if (!d || !d.photo) return '';
  const p = d.photo, raw = x => (/[가-힣]/.test(x) ? `<span lang="ko">${esc(x)}</span>` : esc(x)); // 사람 이름·라이선스 이름은 번역하지 않는다
  const parts = [esc(t('photo.src.' + p.source)), p.author && raw(p.author), p.license && raw(p.license)].filter(Boolean).join(' · ');
  const link = p.page ? ` <a href="${esc(p.page)}" target="_blank" rel="noopener noreferrer">${esc(t('photo.original'))}</a>` : '';
  return `<p class="credit">${esc(t('photo.credit'))} ${parts}${link}<br>${esc(t('photo.note'))}</p>`;
}
const empty = (iconName, msg, label, action) => `<div class="empty">${icon(iconName)}<h2>${esc(msg)}</h2>${btn(label, action)}</div>`;

// ── 연결: Streamlit 통로 또는 서버 주소 ──────────────────────
// Streamlit 안에서는 화면이 요청({id, kind, payload})을 값으로 내보내고, 파이썬이 처리한 결과를 다음 그리기 때 받는다.
const BRIDGE = { active: false, seq: 0, pending: new Map() };
const inFrame = (() => { try { return window.self !== window.top; } catch (e) { return true; } })();
function toStreamlit(type, data) { window.parent.postMessage({ isStreamlitMessage: true, type, ...data }, '*'); }
function applyHealth(h) { h = h || {}; if (API.live !== !!h.ok) { CATALOG.groups = null; CATALOG.state = 'idle'; CATALOG.lists.clear(); CATALOG.pool = null; } API.live = !!h.ok; API.engine = h.engine || ''; API.chat = !!h.chat; API.message = h.message || ''; API.maxSide = h.max_image_side || 1600; API.dishes = h.dishes || 0; }
window.addEventListener('message', event => {
  const data = event.data;
  if (!data || data.type !== 'streamlit:render' || event.source !== window.parent) return;
  const args = data.args || {}, first = !BRIDGE.active;
  BRIDGE.active = true; applyHealth(args.health);
  if (args.height) toStreamlit('streamlit:setFrameHeight', { height: args.height });
  const res = args.response, waiting = res && BRIDGE.pending.get(res.id);
  if (waiting) {
    BRIDGE.pending.delete(res.id); clearTimeout(waiting.timer);
    if (res.ok) waiting.resolve(res.data); else waiting.reject({ code: (res.error && res.error.code) || 'reader', message: (res.error && res.error.message) || '' });
  }
  if (first) render();
});
function bridgeCall(kind, payload, timeoutMs = 180000) {
  return new Promise((resolve, reject) => {
    const id = Date.now().toString(36) + '-' + (++BRIDGE.seq);
    const timer = setTimeout(() => { BRIDGE.pending.delete(id); reject({ code: 'network' }); }, timeoutMs);
    BRIDGE.pending.set(id, { resolve, reject, timer });
    toStreamlit('streamlit:setComponentValue', { value: { id, kind, payload }, dataType: 'json' });
  });
}
async function probe() {
  if (location.protocol === 'file:') return; // 파일로 바로 열면 서버가 없다: 데모 모드
  if (inFrame) { // Streamlit 안인지 알아본다: 준비됐다고 알리면 곧 첫 그리기 신호가 온다
    toStreamlit('streamlit:componentReady', { apiVersion: 1 });
    for (let i = 0; i < 15 && !BRIDGE.active; i++) await new Promise(r => setTimeout(r, 100));
    if (BRIDGE.active) return;
  }
  try {
    const r = await fetch('api/health', { cache: 'no-store' });
    if (r.ok) applyHealth(await r.json());
  } catch (e) { API.live = false; }
  render();
}
function fromServer(e) { // 서버가 준 메뉴 한 줄 → 화면의 메뉴 항목
  const parts = (e.parts || []).map(p => ({ text: p.text, candidates: p.candidates || [], pick: p.candidates && p.candidates[0] && p.candidates[0].confirmed && !e.unclear ? 0 : null }));
  return { id: uid(), live: true, ko: e.text, price: e.price, status: e.status, confidence: e.confidence, price_text: e.price_text, section: e.section, kind: e.kind, unclear: !!e.unclear, options: e.options || [], note: e.note || '', parts };
}
async function apiJson(path, options) {
  let r;
  try { r = await fetch(path, options); } catch (e) { throw { code: 'network' }; }
  let j = null; try { j = await r.json(); } catch (e) { /* 본문이 JSON 이 아님 */ }
  if (!r.ok || !j) throw { code: (j && j.error && j.error.code) || 'reader', message: (j && j.error && j.error.message) || '' };
  return j;
}
/** 사진을 긴 변 maxSide 이하로 줄여 글자(data URL)로 바꾼다. Streamlit 통로는 글자만 지나갈 수 있다. */
async function shrinkImage(file, maxSide) {
  let bitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }); }
  catch (e) { try { bitmap = await createImageBitmap(file); } catch (e2) { throw { code: 'image' }; } }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas'); canvas.width = Math.max(1, Math.round(bitmap.width * scale)); canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const ctx = canvas.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  if (bitmap.close) bitmap.close();
  return canvas.toDataURL('image/jpeg', 0.9);
}
const postJson = (path, payload) => apiJson(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
/** 연결된 쪽(Streamlit 또는 서버)에 일을 시킨다. kind: read(사진 읽기) · match(이름으로 다시 찾기) · catalog(분류별 요리) · chat(질문) */
async function callBackend(kind, payload) {
  if (kind === 'read') {
    if (BRIDGE.active) return bridgeCall('read', { image: await shrinkImage(payload.file, API.maxSide) });
    const body = new FormData(); body.append('file', payload.file);
    return apiJson('api/menu/read', { method: 'POST', body });
  }
  return BRIDGE.active ? bridgeCall(kind, payload) : postJson({ match: 'api/menu/match', catalog: 'api/dishes', chat: 'api/chat' }[kind], payload);
}
/** 메뉴판 사진 → 메뉴 목록. 연결되지 않았거나 샘플 체험이면 샘플 데이터를 돌려준다. */
async function extractMenu(image) {
  if (API.live && image) {
    const j = await callBackend('read', { file: image });
    return { items: j.entries.map(fromServer), info: { live: true, warnings: j.warnings || [], engine: j.engine } };
  }
  await new Promise(r => setTimeout(r, 1200));
  return { items: DEMO.map(r => ({ id: r[0], foodId: r[0], ko: r[1], price: r[2] })), info: { live: false, warnings: [] } };
}
function matchDemoFood(name) { // 샘플 요리 중 어느 언어의 이름으로든 같은 것
  const q = String(name).trim().toLowerCase();
  const hit = DEMO.find(r => r[1] === q || LANGS.some(([l]) => String((I18N[l] || {})['dish.' + r[0] + '.name'] || '').toLowerCase() === q));
  return hit ? hit[0] : null;
}

// ── 화면 그리기 ──────────────────────────────────────────────
const TABS = [['explore', 'home'], ['dishes', 'bowl'], ['chat', 'chat'], ['cart', 'cart'], ['guide', 'guide']]; // [화면, 아이콘]
function render() {
  document.documentElement.lang = userProfile.language;
  document.title = 'TableMate AI';
  $('header').innerHTML = `${navStack.length ? `<button class="ghost" aria-label="${esc(t('nav.back'))}" onclick="back()">‹</button>` : ''}<button class="brand" aria-label="${esc(t('nav.explore'))}" onclick="goHome()"><i class="moon"></i>TableMate AI</button><span class="spacer"></span>${btn(userProfile.language === 'id' ? 'Indonesia' : (LANGS.find(l => l[0] === userProfile.language) || LANGS[0])[1], "go('settings')", 'ghost')}<button class="ghost" aria-label="${esc(t('nav.settings'))}" onclick="go('settings')">${icon('settings')}</button>`;
  const picked = menu(selectedFood);
  const active = currentView === 'dishlist' || (currentView === 'detail' && picked && picked.catalog) ? 'dishes' : ['detail', 'menu', 'recommend'].includes(currentView) ? 'explore' : currentView === 'order' ? 'cart' : currentView;
  $('nav').style.display = userProfile.done ? 'flex' : 'none';
  $('nav').innerHTML = TABS.map(([v, i]) => `<button class="${active === v ? 'active' : ''}" ${active === v ? 'aria-current="page"' : ''} onclick="${v === 'explore' ? 'goHome()' : `go('${v}')`}">${icon(i)}${esc(t('nav.' + v))}${v === 'cart' && cartItems.length ? `<span class="badgecount">${cartItems.reduce((a, c) => a + c.qty, 0)}</span>` : ''}</button>`).join('');
  $('main').innerHTML = ({ settings: settingsView, explore: home, dishes: dishesView, dishlist: dishListView, menu: menuView, detail: detailView, chat: chatView, recommend: recommendView, cart: cartView, order: orderView, guide: guideView }[currentView] || home)();
}

// 첫 화면 · 설정
const chips = (items, key, prefix) => items.map(x => `<button class="chip ${userProfile[key].includes(x) ? 'on' : ''}" aria-pressed="${userProfile[key].includes(x)}" onclick="togglePref('${key}','${x}')">${esc(t(prefix + x))}</button>`).join('');
function togglePref(k, x) { const a = userProfile[k]; userProfile[k] = a.includes(x) ? a.filter(v => v !== x) : [...a, x]; save(); render(); }
function setLanguage(l) { userProfile.language = l; save(); render(); }
const spiceSelect = action => `<select aria-label="${esc(t('settings.spice'))}" onchange="${action}">${[0, 1, 2, 3].map(i => `<option value="${i}" ${userProfile.spice === i ? 'selected' : ''}>${esc(t('spice.' + i))}</option>`).join('')}</select>`;
function settingsView() {
  const head = userProfile.done ? `<h1>${esc(t('settings.title'))}</h1><p class="muted">${esc(t('settings.sub'))}</p>`
    : `<section class="hero small"><div class="hero-text"><p class="hello">${esc(t('home.welcome'))}</p><h1>${esc(t('settings.titleFirst'))}</h1></div><div class="hosts" aria-hidden="true"></div></section><p class="muted">${esc(t('settings.sub'))}</p>`;
  return `${head}
<div class="card"><label>${esc(t('settings.language'))}${userProfile.language === 'en' ? '' : ' · Language'}</label><div class="langs">${LANGS.map(([k, v]) => `<button class="${userProfile.language === k ? 'on' : ''}" lang="${k}" aria-pressed="${userProfile.language === k}" onclick="setLanguage('${k}')">${v}</button>`).join('')}</div>
<label for="culture">${esc(t('settings.culture'))}</label><input id="culture" value="${esc(userProfile.culture)}" placeholder="${esc(t('settings.culturePh'))}" oninput="userProfile.culture=this.value;save()">
<label>${esc(t('settings.allergies'))}</label>${chips(ALLERGIES, 'allergies', 'allergy.')}
<label>${esc(t('settings.diet'))}</label>${chips(DIETS, 'diet', 'diet.')}
<label>${esc(t('settings.tastes'))}</label>${chips(TASTES, 'tastes', 'taste.')}
<label>${esc(t('settings.spice'))}</label>${spiceSelect('userProfile.spice=+this.value;save()')}</div>
<div class="notice">${esc(t('settings.notice'))}</div>${btn(t(userProfile.done ? 'settings.save' : 'settings.start'), "userProfile.done=true;save();navStack=[];go('explore',true)", 'full')}`;
}

// 홈 · 메뉴판 스캔
function home() {
  return `<section class="hero"><div class="hero-text"><p class="hello">${esc(t('home.welcome'))}</p><h1>${esc(t('home.title'))}</h1><p>${esc(t('home.sub'))}</p></div><div class="hosts" aria-hidden="true"></div></section>
<div class="card stack"><h2>${esc(t('home.scanTitle'))}</h2><div class="two"><button onclick="$('camera').click()">${icon('camera')}<br>${esc(t('home.takePhoto'))}</button>${btn(t('home.upload'), "$('upload').click()", 'secondary')}</div>
<input hidden type="file" id="camera" accept="image/*" capture="environment" onchange="chooseFile(this)"><input hidden type="file" id="upload" accept="image/*" onchange="chooseFile(this)">
<p class="sub">${esc(t('home.photoTip'))}</p>
${preview ? `<img class="pic" src="${esc(preview)}" alt="${esc(t('home.previewAlt'))}">${btn(t('home.analyze'), 'analyze()')}` : ''}
${scanError ? `<div class="notice" role="alert">${esc(scanError)}</div>` : ''}
${btn(t('home.sample'), 'analyze(true)', 'ghost')}${scannedMenu.length ? btn(t('home.openSaved'), "go('menu')", 'ghost') : ''}
<small>${esc(API.live ? t('home.modeLive') + (API.engine ? ' · ' + API.engine : '') : t('home.modeDemo'))}${!API.live && API.message ? `<br>${esc(t('scan.err.config'))}<br><span lang="ko">${esc(API.message)}</span>` : ''}</small>
${busy ? `<div class="loading"></div><p id="loadingText">${esc(t('home.loading1'))}</p>` : ''}</div>
<div class="card"><h2>${esc(t('home.browseTitle'))}</h2><p class="muted">${esc(t('home.browseText'))}</p>${btn(t('home.browseButton'), "go('dishes')", 'secondary full')}</div>
<div class="card"><h2>${esc(t('home.heroTitle'))}</h2><p class="muted">${esc(t('home.heroText'))}</p>${btn(t('nav.chat'), "go('chat')", 'ghost full')}</div>`;
}
function chooseFile(e) {
  const f = e.files[0]; if (!f) return;
  if (!f.type.startsWith('image/')) return toast(t('home.pickImage'));
  file = f; scanError = ''; const reader = new FileReader();
  reader.onload = () => { preview = reader.result; render(); }; reader.onerror = () => toast(t('home.readFail')); reader.readAsDataURL(f);
}
function analyze(sample = false) {
  if (busy) return;
  if (cartItems.some(c => !catalogItems[c.id])) return askConfirm(t('home.confirmReplace'), () => runAnalyze(sample)); // 스캔한 메뉴에서 담은 것이 있을 때만 묻는다
  runAnalyze(sample);
}
async function runAnalyze(sample) {
  busy = true; scanError = ''; render();
  let i = 1; const timer = setInterval(() => { if ($('loadingText')) $('loadingText').textContent = t('home.loading' + Math.min(++i, 3)); }, 450);
  try {
    const result = await extractMenu(sample ? null : file);
    scannedMenu = result.items; scanInfo = result.info; cartItems = cartItems.filter(c => catalogItems[c.id]); selectedFood = null; search = ''; category = 'All'; spiceFilter = 'All'; save();
    busy = false; go('menu');
  } catch (err) {
    scanError = t(hasText('scan.err.' + err.code) ? 'scan.err.' + err.code : 'scan.err.reader');
  } finally { busy = false; clearInterval(timer); render(); }
}

// 메뉴 목록
function statusChips(m) {
  if (!m.live) return '';
  const out = [];
  if (m.kind && m.kind !== 'dish') out.push(`<span class="chip plain">${esc(t('menu.kind.' + m.kind))}</span>`);
  if (needsCheck(m)) out.push(`<span class="chip info">${esc(t('menu.status.check'))}</span>`);
  else if (!info(m) && m.kind === 'dish') out.push(`<span class="chip plain">${esc(t('menu.status.unknown'))}</span>`);
  if (m.unclear) out.push(`<span class="chip plain">${esc(t('menu.status.unclear'))}</span>`);
  return out.join('');
}
function categories() { const seen = []; for (const m of scannedMenu) { const d = info(m); if (d && d.category && !seen.includes(d.category)) seen.push(d.category); } return seen; }
function menuView() {
  const cats = categories();
  return `<div class="row"><div class="grow"><div class="eyebrow">${esc(t(scanInfo.live ? 'menu.eyebrowLive' : 'menu.eyebrowDemo'))}</div><h1>${esc(t('menu.title'))}</h1><p class="muted">${esc(t('menu.count', { n: scannedMenu.length }))}</p></div>${btn(t('common.edit'), 'editMenu()', 'ghost')}</div>
${(scanInfo.warnings || []).map(w => (hasText('scan.warn.' + w) ? `<div class="notice">${esc(t('scan.warn.' + w))}</div>` : '')).join('')}
<div class="stack"><input aria-label="${esc(t('menu.search'))}" placeholder="${esc(t('menu.search'))}" value="${esc(search)}" oninput="search=this.value;updateList()">
<div class="two"><select aria-label="${esc(t('menu.catAll'))}" onchange="category=this.value;updateList()"><option value="All">${esc(t('menu.catAll'))}</option>${cats.map(c => `<option value="${esc(c)}" ${category === c ? 'selected' : ''}>${esc(t('cat.' + c))}</option>`).join('')}</select>
<select aria-label="${esc(t('menu.spiceAny'))}" onchange="spiceFilter=this.value;updateList()">${['All', '0', '1', '2', '3'].map(x => `<option value="${x}" ${spiceFilter === x ? 'selected' : ''}>${x === 'All' ? esc(t('menu.spiceAny')) : x + ' / 3'}</option>`).join('')}</select></div>
<label><input style="width:auto" type="checkbox" ${dietFilter ? 'checked' : ''} onchange="dietFilter=this.checked;updateList()"> ${esc(t('menu.hideConflicts'))}</label>${btn(t('menu.findForMe'), "go('recommend')")}</div>
<div id="foodList">${listHTML()}</div>${btn(t('nav.chat'), "go('chat')", 'secondary full')}`;
}
/** 요리 카드 하나. 스캔한 메뉴와 분류별 한식이 함께 쓴다 (한식 목록에는 가격이 없다). */
function foodCard(m) {
  const d = info(m), text = d ? dDesc(d).text : '', roman = d && d.roman && userProfile.language !== 'ko' ? d.roman : '';
  return `<article class="card food">${pic(d)}<div class="grow"><h3><button onclick="openFood('${m.id}')">${esc(title(m))}</button></h3>
<small>${[m.ko !== title(m) ? `<span lang="ko">${esc(m.ko)}</span>` : '', esc(roman), !m.catalog && d && catLabel(d) ? esc(catLabel(d)) : ''].filter(Boolean).join(' · ')}</small>${m.catalog ? '' : `<p class="price">${money(m.price)}</p>`}
<p class="clamp">${esc(text || (needsCheck(m) ? t('detail.checkHelp') : t('menu.noKnowledge')))}</p>${d ? `<div><small>${esc(t('menu.spiceLabel'))}</small> ${spiceHTML(m)}</div>` : ''}
<div>${statusChips(m)}${warning(m)}</div><div class="row">${btn(t('common.details'), `openFood('${m.id}')`, 'ghost')}<button aria-label="${esc(t('detail.addCart'))}" onclick="add('${m.id}')">+</button></div></div></article>`;
}
function listHTML() {
  const q = search.toLowerCase();
  const list = scannedMenu.filter(m => { const d = info(m); return (m.ko + ' ' + title(m)).toLowerCase().includes(q) && (category === 'All' || (d && d.category === category)) && (spiceFilter === 'All' || (d && String(d.spice) === spiceFilter)) && (!dietFilter || !conflicts(m).length); });
  if (!list.length) return `<div class="empty">${esc(t('menu.empty'))}</div>`;
  return list.map(foodCard).join('');
}
function updateList() { $('foodList').innerHTML = listHTML(); }
function editRow(m) { return `<div class="row" data-id="${esc(m.id)}" style="margin:8px 0"><input aria-label="${esc(t('edit.name'))}" lang="ko" value="${esc(m.ko)}" placeholder="${esc(t('edit.name'))}"><input aria-label="${esc(t('edit.price'))}" type="number" min="0" step="1" value="${m.price == null ? '' : m.price}" placeholder="${esc(t('edit.price'))}"><button class="ghost" aria-label="${esc(t('common.remove'))}" onclick="this.parentElement.remove()">×</button></div>`; }
function addEditRow() { $('editRows').insertAdjacentHTML('beforeend', editRow({ id: uid(), ko: '', price: null })); }
function editMenu() { modal(`<h2>${esc(t('edit.title'))}</h2><p class="muted">${esc(t('edit.sub'))}</p><div id="editRows">${scannedMenu.map(editRow).join('')}</div>${btn(t('edit.add'), 'addEditRow()', 'secondary full')}<hr><div class="two">${btn(t('common.cancel'), 'closeModal()', 'ghost')}${btn(t('edit.save'), 'saveMenu()')}</div>`); }
async function saveMenu() {
  const next = [], rematch = [];
  for (const r of [...$('editRows').children]) {
    const [n, p] = r.querySelectorAll('input'), name = n.value.trim(); if (!name) continue;
    const v = p.value === '' ? null : Number(p.value);
    if (v !== null && (!Number.isSafeInteger(v) || v < 0)) return toast(t('edit.badPrice'));
    const old = menu(r.dataset.id);
    if (old && old.ko === name) next.push({ ...old, price: v });
    else if (scanInfo.live) { const item = { id: r.dataset.id, live: true, ko: name, price: v, kind: 'dish', unclear: false, options: [], note: '', parts: [] }; next.push(item); rematch.push(item); }
    else next.push({ id: r.dataset.id, ko: name, foodId: matchDemoFood(name), price: v });
  }
  if (rematch.length && API.live) {
    try {
      const j = await callBackend('match', { names: rematch.map(x => x.ko) });
      j.entries.forEach((e, i) => { if (rematch[i]) Object.assign(rematch[i], fromServer(e), { id: rematch[i].id, price: rematch[i].price }); });
    } catch (err) { toast(t('scan.err.network')); }
  }
  scannedMenu = next; cartItems = cartItems.filter(c => menu(c.id)); save(); closeModal(); render();
}

// 분류별 한식: 사진 없이 요리를 골라 담는다
const hash = text => { let h = 2166136261; for (const ch of String(text)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return (h >>> 0).toString(36); };
function registerDish(dish) { // 서버가 준 요리 하나 → 장바구니·상세에서 쓰는 메뉴 항목 (스캔한 메뉴 한 줄과 같은 모양)
  const id = 'c' + hash(dish.name_ko);
  catalogItems[id] = { id, live: true, catalog: true, ko: dish.name_ko, price: null, kind: 'dish', unclear: false, options: [], note: '', parts: [{ text: dish.name_ko, candidates: [{ ...dish, relation: 'exact', confirmed: true }], pick: 0 }] };
  return id;
}
function registerDemo(foodId) { const id = 'cd' + foodId; catalogItems[id] = { id, catalog: true, foodId, ko: demoDishes[foodId].ko, price: null }; return id; }
function groupCategories(raw) { // 자료의 분류 이름("국 [Guk]", "탕 [Tang]" …)을 화면의 종류로 묶는다
  const groups = [];
  for (const c of raw) { const key = catKey(c.name); let g = groups.find(x => x.key === key); if (!g) groups.push(g = { key, raw: [], count: 0 }); g.raw.push(c.name); g.count += c.count; }
  return groups.sort((a, b) => CAT_ORDER.indexOf(a.key) - CAT_ORDER.indexOf(b.key));
}
async function loadCatalog() {
  CATALOG.state = 'loading';
  try {
    CATALOG.groups = API.live ? groupCategories((await callBackend('catalog', {})).categories) : demoGroups();
    CATALOG.state = CATALOG.groups.length ? 'ok' : 'empty';
  } catch (e) { CATALOG.state = 'error'; }
  if (currentView === 'dishes') render();
}
function demoGroups() { const groups = []; for (const r of DEMO) { let g = groups.find(x => x.key === r[3]); if (!g) groups.push(g = { key: r[3], raw: [], count: 0 }); g.count++; } return groups.sort((a, b) => CAT_ORDER.indexOf(a.key) - CAT_ORDER.indexOf(b.key)); }
function dishesView() {
  if (CATALOG.state === 'idle') loadCatalog();
  const body = CATALOG.state === 'ok' ? `<div class="tiles">${CATALOG.groups.map(g => `<button class="tile" onclick="openCategory('${g.key}')"><span class="emoji" aria-hidden="true">${EMOJI[g.key] || EMOJI.other}</span>${esc(t('cat.' + g.key))}<small>${g.count}</small></button>`).join('')}</div>`
    : CATALOG.state === 'error' ? `<div class="notice" role="alert">${esc(t('dishes.error'))}</div>${btn(t('common.retry'), "CATALOG.state='idle';render()", 'secondary full')}`
    : CATALOG.state === 'empty' ? `<div class="empty">${esc(t('dishes.empty'))}</div>`
    : `<div class="loading"></div><p class="sub">${esc(t('dishes.loading'))}</p>`;
  return `<h1>${esc(t('dishes.title'))}</h1><p class="muted">${esc(t('dishes.sub'))}</p>
<form class="searchbar" onsubmit="event.preventDefault();searchDishes($('dishQuery').value)"><input id="dishQuery" value="${esc(dishQuery)}" placeholder="${esc(t('dishes.search'))}" aria-label="${esc(t('dishes.search'))}" autocomplete="off" maxlength="60"><button aria-label="${esc(t('dishes.search'))}">${icon('search')}</button></form>
${API.live ? '' : `<div class="notice">${esc(t('dishes.demo'))}</div>`}${body}`;
}
function openCategory(key) { dishFilter = { cat: key }; go('dishlist'); }
function searchDishes(q) { q = String(q).trim(); if (!q) return; dishQuery = q; dishFilter = { query: q }; go('dishlist'); }
function retryDishes() { CATALOG.lists.delete(JSON.stringify(dishFilter)); render(); }
async function loadDishes(f) {
  const key = JSON.stringify(f); CATALOG.lists.set(key, { state: 'loading' });
  try {
    let ids, total;
    if (API.live) {
      if (f.cat && !CATALOG.groups) CATALOG.groups = groupCategories((await callBackend('catalog', {})).categories);
      const group = f.cat && CATALOG.groups.find(x => x.key === f.cat);
      const j = await callBackend('catalog', f.cat ? { categories: group ? group.raw : [] } : { query: f.query });
      ids = j.dishes.map(registerDish); total = j.total;
    } else { // 데모: 샘플 요리 10개에서 찾는다 (어느 언어의 이름으로든)
      const q = (f.query || '').toLowerCase();
      ids = DEMO.filter(r => (f.cat ? r[3] === f.cat : r[1].includes(q) || LANGS.some(([l]) => String((I18N[l] || {})['dish.' + r[0] + '.name'] || '').toLowerCase().includes(q)))).map(r => registerDemo(r[0]));
      total = ids.length;
    }
    CATALOG.lists.set(key, { state: 'ok', ids, total });
  } catch (e) { CATALOG.lists.set(key, { state: 'error' }); }
  if (currentView === 'dishlist' && JSON.stringify(dishFilter) === key) render();
}
function dishListView() {
  const f = dishFilter; if (!f) return dishesView();
  const key = JSON.stringify(f);
  if (!CATALOG.lists.has(key)) loadDishes(f);
  const list = CATALOG.lists.get(key), head = `<h1>${esc(f.cat ? t('cat.' + f.cat) : t('dishes.results', { q: f.query }))}</h1>`;
  if (list.state === 'loading') return `${head}<div class="loading"></div><p class="sub">${esc(t('dishes.loading'))}</p>`;
  if (list.state === 'error') return `${head}<div class="notice" role="alert">${esc(t('dishes.error'))}</div>${btn(t('common.retry'), 'retryDishes()', 'secondary full')}`;
  if (!list.ids.length) return `${head}<div class="empty">${esc(t('dishes.empty'))}</div>`;
  return `${head}<p class="muted">${esc(t('menu.count', { n: list.total }))}</p><div class="notice">${esc(t('dishes.notice'))}</div>
${list.total > list.ids.length ? `<p class="sub">${esc(t('dishes.more', { n: list.total, shown: list.ids.length }))}</p>` : ''}${list.ids.map(id => foodCard(menu(id))).join('')}`;
}

// 요리 상세
function openFood(id) { selectedFood = id; go('detail'); }
function pickCandidate(partIndex, candIndex) { const m = menu(selectedFood); if (!m || !m.parts[partIndex]) return; m.parts[partIndex].pick = candIndex; save(); render(); }
function dishBlock(d, m) {
  const desc = dDesc(d), parts = [];
  parts.push(`<h3>${esc(t('detail.about'))}</h3><p>${esc(desc.text || t('menu.noKnowledge'))}</p>${desc.fallback ? `<p class="sub">${esc(t('detail.src.fallback'))}</p>` : ''}`);
  if (d.src === 'demo') {
    parts.push(`<h3>${esc(t('detail.ingredients'))}</h3>${dIngredients(d).map(x => `<span class="chip">${esc(x)}</span>`).join('')}<hr>
<h3>${esc(t('detail.taste'))}</h3><p>${esc(t('taste.' + d.taste))} · ${esc(t('detail.texture.' + (d.category === 'noodles' ? 'noodles' : d.category === 'stew' ? 'stew' : 'other')))}</p>
<h3>${esc(t('detail.spice'))}</h3><p>${spiceHTMLFor([d])}</p><h3>${esc(t('detail.cooking'))}</h3><p>${esc(t('dish.' + d.id + '.cook'))}</p>`);
  } else {
    const n = d.observations;
    if (n) {
      parts.push(`<h3>${esc(t('detail.observedIngredients', { n }))}</h3>${d.ingredients.map(x => `<span class="chip">${foodHTML(x.ko, x.names)} · ${x.count}/${n}</span>`).join('') || esc(t('common.unknown'))}
<h3>${esc(t('detail.observedAllergens'))}</h3>${d.allergens.length ? d.allergens.map(x => `<span class="chip warn">${foodHTML(x.ko)} · ${x.count}/${n}</span>`).join('') : `<p class="sub">${esc(t('detail.noAllergenRecord'))}</p>`}`);
    }
    parts.push(`<h3>${esc(t('detail.spice'))}</h3><p>${spiceHTMLFor([d])}</p>${d.spice == null && maySpicy(d) ? `<p class="sub">${esc(t('info.maySpicyHelp'))}</p>` : ''}`);
  }
  const sources = d.src === 'demo' ? `<details><summary>${esc(t('detail.sourcesDemo'))}</summary>${esc(t('detail.sourcesDemoText'))}</details>`
    : `<details><summary>${esc(t('detail.sources'))}</summary>${[d.nameSource === 'menu800' || Object.keys(d.desc).length ? t('detail.src.menu800') : '', d.observations ? t('detail.src.aihub', { n: d.observations }) : '', d.nameSource === 'aihub' && userProfile.language !== 'ko' ? t('detail.src.unverified') : ''].filter(Boolean).map(esc).join('<br>')}</details>`;
  return `<div class="card">${dishesOf(m).length > 1 ? `<h2>${esc(dName(d))} <small lang="ko">${esc(d.ko)}</small></h2>` : ''}${parts.join('')}${sources}</div>`;
}
function candidateBlock(m) {
  return (m.parts || []).map((p, pi) => {
    if (!p.candidates.length || (p.pick != null && p.pick >= 0)) return '';
    if (p.pick === -1) return '';
    return `<div class="cand"><h3>${esc(t('detail.isThis'))}</h3><p class="sub">${esc(t('detail.boardText'))}: <span lang="ko" class="ko">${esc(p.text)}</span></p><p class="sub">${esc(t('detail.checkHelp'))}</p>
${p.candidates.map((c, ci) => { const d = liveDish(c); return `<div class="row" style="margin:8px 0"><div class="grow"><b>${esc(dName(d))}</b> <span lang="ko">${esc(c.name_ko)}</span><br><small>${esc(t('detail.relation.' + (hasText('detail.relation.' + c.relation) ? c.relation : 'related')))}</small></div>${btn(t('detail.confirmYes'), `pickCandidate(${pi},${ci})`, 'secondary')}</div>`; }).join('')}
${btn(t('detail.confirmNo'), `pickCandidate(${pi},-1)`, 'ghost full')}</div>`;
  }).join('');
}
function detailView() {
  const m = menu(selectedFood); if (!m) return empty('explore', t('detail.choose'), t('menu.title'), "go('menu')");
  const ds = dishesOf(m), d = ds[0];
  return `${pic(d)}${photoCredit(d)}<div class="eyebrow" style="margin-top:18px">${esc(d ? catLabel(d) : t('common.unknown'))}</div><h1>${esc(title(m))}</h1><p><span lang="ko">${esc(m.ko)}</span>${d && d.roman ? ' · ' + esc(d.roman) : ''} · <b class="price">${money(m.price)}</b>${m.options && m.options.length ? ` · ${esc(t('menu.option', { items: m.options.join(' / ') }))}` : ''}</p>
<div>${statusChips(m)}</div>${candidateBlock(m)}
${ds.length ? ds.map(x => dishBlock(x, m)).join('') : (needsCheck(m) ? '' : `<div class="card"><p>${esc(t('detail.unknownHelp'))}</p></div>`)}
<div class="card"><h3>${esc(t('detail.dietary'))}</h3>${dishFacts(m) || warning(m)}<div class="notice">${esc(t('reminder'))}</div></div>
<div class="stack">${btn(t('detail.askAI'), "askAboutDish()", 'secondary')}${btn(t('detail.addCart'), `add('${m.id}')`)}${btn(t('detail.askStaff'), 'staffQuestion()', 'ghost')}</div>`;
}
function staffQuestion() { const m = menu(selectedFood); modal(`<h2>${esc(t('staff.title'))}</h2><p class="sub">${esc(t('staff.show'))}</p><div class="staff" lang="ko">${esc((m ? m.ko : '이 음식') + '에 어떤 재료가 들어가나요?\n' + restrictionKorean())}</div><p class="sub">${esc(t('staff.meaning'))}</p>${btn(t('common.close'), 'closeModal()', 'full')}`); }

// AI 에게 묻기 (데모는 정해진 종류의 질문에만 답한다. 서버에 /api/chat 이 있으면 그것을 쓴다)
const QUESTIONS = [{ intent: 'describe', demo: 'bibimbap' }, { intent: 'mild' }, { intent: 'pork', selected: true }, { intent: 'difference' }, { intent: 'recommend', b: 30000, n: 2 }, { intent: 'howto', demo: 'samgyeopsal' }, { intent: 'peanut' }, { intent: 'suggest' }];
const INTENT_WORDS = [ // 직접 입력한 질문의 종류를 8개 언어의 낱말로 알아본다 (위에서부터 먼저 맞는 것)
  ['difference', /differen|차이|다른가|다르|달라|違い|区别|區別|不同|khác|ต่างกัน|แตกต่าง|beda/i],
  ['peanut', /peanut|땅콩|ピーナッツ|落花生|花生|đậu phộng|ถั่วลิสง|kacang tanah/i],
  ['mild', /not spicy|non-spicy|mild|안 ?매운|안 ?맵|맵지 않|辛くない|不辣|không cay|ไม่เผ็ด|tidak pedas/i],
  ['recommend', /recommend|suggest|추천|おすすめ|オススメ|推荐|推薦|gợi ý|แนะนำ|rekomendasi/i],
  ['howto', /how (do|to|should)\b.*\beat|먹는 ?(방법|법)|어떻게 먹|食べ方|どうやって食べ|怎么吃|怎麼吃|cách ăn|ăn .*thế nào|วิธีกิน|กินอย่างไร|กินยังไง|cara makan/i],
  ['pork', /pork|돼지|豚|猪肉|豬肉|thịt heo|thịt lợn|หมู|babi/i],
];
// 기호에 맞는 음식 추천: 질문에서 읽어 내는 바람 (8개 언어의 낱말). 요리는 수집한 자료 안에서만 고른다.
// 낱말 표에서 '<'는 "앞에 글자가 붙지 않음", '>'는 "뒤에 글자가 붙지 않음"이다. 짧은 낱말이 다른 말 속에서 걸리지 않게 한다 (price 의 rice, Rekomendasikan 의 ikan).
const wordsRe = src => new RegExp(src.replace(/</g, '(?<!\\p{L})').replace(/>/g, '(?!\\p{L})'), 'iu');
const WANT_CATS = [ // [해당하는 종류들, 알아보는 낱말]. 첫 종류의 이름을 '반영한 조건'에 보여 준다
  [['soup', 'stew', 'hotpot'], wordsRe('국물|찌개|전골|탕 ?요리|국 ?요리|국밥|<soup|<stew|broth|スープ|汁物|鍋|チゲ|汤|湯|锅|鍋|<canh>|<lẩu>|<súp>|ซุป|แกง|ต้ม|<sup>|<kuah>')],
  [['noodles'], wordsRe('국수|냉면|라면|면 ?요리|면류|noodle|麺|ラーメン|面条|面食|麵|拉面|<mì>|<miến>|<bún>|ก๋วยเตี๋ยว|บะหมี่|เส้น|<mie?>')],
  [['rice'], wordsRe('덮밥|비빔밥|볶음밥|밥 ?요리|밥류|<rice>|ご飯|丼|米饭|饭|飯|<cơm>|ข้าว|<nasi>')],
  [['grilled', 'meat'], wordsRe('구이|바비큐|고기 ?요리|<bbq>|barbecue|<grill|焼き?肉|焼き|烤|<nướng>|ย่าง|ปิ้ง|panggang|<bakar>')],
  [['pancake'], wordsRe('부침|파전|전 ?요리|pancake|チヂミ|煎饼|煎餅|bánh xèo|จอน|panekuk')],
  [['dumpling'], wordsRe('만두|dumpling|餃子|饺子|há cảo|เกี๊ยว|pangsit')],
  [['porridge'], wordsRe('죽 ?요리|전복죽|porridge|お粥|粥|<cháo>|โจ๊ก|<bubur>')],
];
const WANT_FOODS = [ // [문구 키, 알아보는 낱말, 샘플 요리의 재료 키, 자료에서 찾을 한국어 낱말]
  ['chicken', wordsRe('닭|치킨|chicken|鶏|鸡|雞|<gà>|ไก่|<ayam>'), ['chicken'], K.chicken],
  ['beef', wordsRe('소고기|쇠고기|한우|<beef|牛肉|牛(?![奶乳油])'), ['beef'], K.beef],
  ['pork', wordsRe('돼지|삼겹|<pork|豚|猪肉|豬肉|thịt heo|thịt lợn|หมู|<babi>'), ['pork'], K.pork],
  ['seafood', wordsRe('해물|해산물|생선|seafood|<fish|海鮮|海鲜|魚|鱼|hải sản|<cá>|ทะเล|ปลา|<laut>|<ikan>'), SEAFOOD, [...K.fish, ...K.shell]],
  ['tofu', wordsRe('두부|tofu|豆腐|đậu phụ|đậu hũ|เต้าหู้|<tahu>'), ['tofu'], ['두부']],
];
const WANT_SPICY = wordsRe('매운|매콤|얼큰|<spicy|辛い|辛口|辣|<cay>|เผ็ด|<pedas>');
const WANT_VEG = wordsRe('채식|채소|야채|나물|vegetarian|<vegan|vegetable|veggie|ベジタリアン|野菜|素食|蔬菜|ăn chay|<chay>|<rau>|มังสวิรัติ|ผัก|<sayur');
const WANT_WITHOUT = wordsRe('빼고|없는|없이|말고|제외|without|<no>|except|抜き|なし|不要|不含|没有|沒有|không có|ไม่ใส่|ไม่มี|<tanpa>'); // 이 말이 있으면 나온 재료를 '빼는 것'으로 본다
const WANT_RECOMMEND = wordsRe('recommend|suggest|추천|おすすめ|オススメ|お勧め|推荐|推薦|gợi ý|แนะนำ|rekomendasi');
const TASTE_WORDS = { sweet: ['달콤', '단맛', '달달', '꿀', '조청'], salty: ['짭짤', '짭조름', '간장'], savory: ['구수', '고소', '담백', '감칠', '진한'], sour: ['새콤', '시큼', '식초', '신맛'] };
function readWishes(text) {
  const mild = INTENT_WORDS.find(x => x[0] === 'mild')[1].test(text), foods = WANT_FOODS.filter(x => x[1].test(text)).map(x => x[0]), without = WANT_WITHOUT.test(text);
  return { mild, spicy: !mild && WANT_SPICY.test(text), cats: WANT_CATS.filter(x => x[1].test(text)).map(x => x[0][0]), foods: without ? [] : foods, avoid: without ? foods : [], veg: WANT_VEG.test(text) };
}
const foodLabel = key => t(key === 'seafood' ? 'crit.seafood' : 'food.' + key);
/** 이 메뉴에 그 재료가 얼마나 드러나는가. 0: 보이지 않음, 1: 재료 기록이나 설명에 있음, 2: 이름에 있음 */
function foodHit(m, key) {
  const want = WANT_FOODS.find(x => x[0] === key); let best = 0;
  for (const d of dishesOf(m)) {
    if (d.src === 'demo') { if (d.ingredients.some(i => want[2].includes(i))) best = Math.max(best, 1); continue; }
    const words = want[3], long = words.filter(inText);
    if (long.some(w => d.ko.includes(w))) best = 2;
    else if ([...d.ingredients, ...d.allergens].some(x => words.some(w => (w.length > 1 ? x.ko.includes(w) : x.ko === w))) || long.some(w => (d.desc.ko || '').includes(w))) best = Math.max(best, 1);
  }
  return best;
}
/** 추천에 쓰는 요리들: 실제 메뉴판 자료에도 나오는 요리 (데모에서는 샘플 10개) */
async function ensurePool() {
  if (CATALOG.pool) return CATALOG.pool;
  CATALOG.pool = API.live ? (await callBackend('catalog', { popular: true })).dishes.map(registerDish) : DEMO.map(r => registerDemo(r[0]));
  return CATALOG.pool;
}
/** 설정(알레르기·식이 제한·매운 정도·좋아하는 맛)과 질문의 바람에 맞는 요리를 고른다. 메뉴판에 자주 나오는 요리가 먼저다. */
function suggestDishes(pool, wish, profile) {
  const who = { ...profile, diet: wish.veg && !profile.diet.includes('vegetarian') ? [...profile.diet, 'vegetarian'] : profile.diet };
  const cats = WANT_CATS.filter(x => wish.cats.includes(x[0][0])).flatMap(x => x[0]), scored = [];
  const byName = new Map(pool.map(id => [menu(id).ko, id])), limited = who.allergies.length || who.diet.length;
  for (const id of pool) {
    const m = menu(id), d = info(m); if (!d) continue;
    if (conflicts(m, who).length) continue; // 알레르기·식이 제한과 겹치는 기록이 있으면 뺀다
    if (limited && d.src === 'live' && !d.ingredients.length && !d.allergens.length) continue; // 재료 기록이 아예 없는 요리는 제한이 있는 사람에게 권하지 않는다
    if (limited) { // 이름이 '…김밥'·'…비빔밥'처럼 끝나면 바탕이 되는 요리(김밥·비빔밥)의 기록도 본다. 기록이 적은 요리를 조심하기 위해서다.
      let base = false;
      for (let i = 1; i <= m.ko.length - 2 && !base; i++) { const b = byName.get(m.ko.slice(i)); base = !!b && conflicts(menu(b), who).length > 0; }
      if (base) continue;
    }
    const s = spiceOf(m), hot = s.may || (s.level != null && s.level >= 2);
    if (wish.mild ? (s.may || s.level > 0) : wish.spicy ? !hot : overSpice(m, profile)) continue;
    if (cats.length && !cats.includes(d.category)) continue;
    const hits = wish.foods.map(k => foodHit(m, k));
    if (hits.includes(0) || wish.avoid.some(k => foodHit(m, k))) continue;
    const text = d.src === 'demo' ? '' : dishText(d);
    const liked = profile.tastes.filter(k => (k === 'spicy' ? hot : d.src === 'demo' ? d.taste === k : (TASTE_WORDS[k] || []).some(w => text.includes(w)))).length;
    scored.push({ id, cat: d.category, score: Math.log2(1 + (d.observations || 1)) + liked * 1.5 + hits.filter(h => h === 2).length * 3 }); // 메뉴판에 자주 나오는 요리, 좋아하는 맛, 이름에 원하는 재료가 있는 요리가 먼저
  }
  scored.sort((a, b) => b.score - a.score);
  const picked = [], perCat = {};
  for (const x of scored) { perCat[x.cat] = (perCat[x.cat] || 0) + 1; if (perCat[x.cat] > 2 && !cats.length) continue; picked.push(x.id); if (picked.length === 5) break; } // 종류가 한쪽으로 쏠리지 않게
  return picked;
}
function wishLabels(a) { // 추천에 반영한 조건을 사용자의 언어로
  const w = a.wish || {}, who = a.who || {};
  const diet = [...new Set([...(who.diet || []), ...(w.veg ? ['vegetarian'] : [])])].map(k => t('diet.' + k)); // '돼지고기 제외'처럼 그 자체가 조건인 말
  const setting = !w.mild && !w.spicy && who.spice <= 1 ? t('crit.spiceSetting') : ''; // 설정한 매운 정도가 낮아 '매울 수 있음'을 뺀 경우
  const out = [w.mild && t('crit.notSpicy'), w.spicy && t('crit.spicy'), setting, ...(w.cats || []).map(k => t('cat.' + k)), ...(w.foods || []).map(foodLabel), ...(who.tastes || []).map(k => t('taste.' + k)), ...diet].filter(Boolean);
  const without = [...(w.avoid || []).map(foodLabel), ...(who.allergies || []).map(k => t('allergy.' + k))];
  return without.length ? [...out, t('crit.exclude', { items: without.join(', ') })] : out;
}
const pickText = d => { if (!d) return ''; const text = dDesc(d).text, ing = text ? [] : dIngredients(d); return text || (ing.length ? t('chat.a.ingredients', { items: ing.join(', ') }) : ''); }; // 설명이 없는 요리(메뉴판 자료에만 있는 이름)는 기록된 재료를 보여 준다
function pickHTML(id) { // 대화 안에 보여 주는 추천 요리 하나
  const m = menu(id); if (!m) return '';
  const d = info(m);
  return `<div class="pick"><b>${esc(title(m))}</b> ${koName(m)}<div class="sub clamp">${esc(pickText(d))}</div><div><small>${esc(t('menu.spiceLabel'))}</small> ${spiceHTML(m)} ${warning(m)}</div><div class="row">${btn(t('common.details'), `openFood('${id}')`, 'ghost')}${btn(t('detail.addCart'), `add('${id}')`, 'secondary')}</div></div>`;
}
const nameParts = name => [name, ...String(name).split(/[()（）]/)].map(x => x.trim().toLowerCase()).filter(x => x.length >= 2);
function findScanned(q) { // 질문에 나온 요리가 스캔한 메뉴에 있는가. 여러 개가 걸리면 이름이 가장 길게 맞는 것 ('돌솥비빔밥'을 물었는데 '비빔밥'을 고르지 않게)
  const text = q.toLowerCase(); let best = null, size = 0;
  for (const x of scannedMenu) {
    const length = Math.max(0, ...[x.ko.toLowerCase(), ...nameParts(title(x))].filter(n => n && text.includes(n)).map(n => n.length));
    if (length > size) { best = x; size = length; }
  }
  return best ? { menu: best.id } : null;
}
function findDemo(q) { // 샘플 요리 10개에서 찾는다 (서버에 연결되지 않았을 때)
  const text = q.toLowerCase(), hit = DEMO.find(r => text.includes(r[1]) || text.includes(r[0]) || LANGS.some(([l]) => nameParts((I18N[l] || {})['dish.' + r[0] + '.name'] || '').some(n => text.includes(n))));
  return hit ? { demo: hit[0] } : null;
}
/** 수집한 전체 자료에서 질문에 나온 요리를 찾는다. named: 요리 이름이 질문에 그대로 있었는가 (아니면 낱말로 찾은 결과) */
async function lookupDishes(message) {
  if (!API.live) return null;
  try { const j = await callBackend('catalog', { mention: message }); return { ids: (j.dishes || []).map(registerDish), total: j.total || 0, named: !!j.named, exact: !!j.exact, terms: j.terms || [] }; }
  catch (e) { return null; }
}
const searchAnswer = (found, n = 5) => ({ intent: 'search', ids: found.ids.slice(0, n), total: found.named ? Math.min(found.total, n) : found.total, terms: found.terms.slice(0, 3), named: found.named, status: 'live' });
function refItem(ref) { if (!ref) return null; if (ref.menu) return menu(ref.menu) || null; return { id: 'demo:' + ref.demo, foodId: ref.demo, ko: demoDishes[ref.demo].ko, price: null }; }
/** 질문에 대한 답을 '무슨 답인지'로 돌려준다. 글은 화면에 그릴 때 현재 언어로 만든다 (언어를 바꾸면 대화도 따라 바뀐다). */
// 요리를 '찾는' 말에 붙는 낱말들. 질문에서 찾은 낱말과 이 말들을 빼고 남는 것이 없으면 문장 질문이 아니라 검색이다 ("가리비", "가리비 들어간 음식", "seafood dishes").
// 남는 말이 있으면 ("Does it contain peanuts?", "반찬은 리필 되나요?") 검색이 아니므로 LangGraph 가 답한다. 모르는 말은 남는 말로 치므로 헷갈리면 LangGraph 쪽으로 간다.
const SEARCH_WORDS = new Set(('들어간 들어있는 들어 있는 넣은 든 요리 음식 메뉴 종류 뭐 무엇 어떤 무슨 것 거 좀 있어요 있나요 있어 있습니까 있을까요 알려줘 알려주세요 알려 주세요 찾아줘 찾아주세요 찾아 보여줘 보여주세요 보여 검색 ' +
  'dish dishes food foods menu menus meal meals with containing made of from any some show me find search list what which are is there do you have the a an korean please ' +
  'món các những có gì nào với thực đơn tìm ' + 'makanan masakan hidangan menu dengan ada apa saja yang cari tolong').split(' '));
const SEARCH_GLUED = ['を使った', 'が入った', 'の入った', '入りの', '入り', 'はありますか', 'ありますか', 'を教えて', '教えて', 'ください', '料理', 'メニュー', '食べ物', 'の', 'は', 'が', 'を', // 띄어 쓰지 않는 말은 글자 묶음으로 지운다
  '有什么', '有什麼', '有哪些', '什么', '什麼', '哪些', '菜单', '菜單', '料理', '的菜', '菜', '的', '有', '吗', '嗎', '呢', '含', '带', '帶',
  'อาหารที่มี', 'เมนูที่มี', 'อาหาร', 'เมนู', 'อะไรบ้าง', 'อะไร', 'บ้าง', 'ที่มี', 'ที่ใส่', 'ใส่', 'มี', 'ไหม', 'ครับ', 'ค่ะ', 'คะ'];
const KO_PARTICLE = /(이랑|으로|이|가|은|는|을|를|의|에|도|만|로|랑|와|과|들)$/;
function isDishSearch(message, terms) {
  let rest = ' ' + String(message).toLowerCase() + ' ';
  for (const term of [...(terms || [])].sort((a, b) => String(b).length - String(a).length)) rest = rest.split(String(term).toLowerCase()).join(' ');
  if (/[\u3040-\u30ff\u4e00-\u9fff\u0e00-\u0e7f]/.test(rest)) for (const w of SEARCH_GLUED) rest = rest.split(w).join(' ');
  return rest.split(/[^\p{L}\p{N}]+/u).filter(Boolean).every(w => SEARCH_WORDS.has(w) || SEARCH_WORDS.has(w.replace(KO_PARTICLE, '')) || KO_PARTICLE.test(w) && !w.replace(KO_PARTICLE, ''));
}
async function sendChatMessage(message, preset) {
  const localRecommendation = (preset && ['recommend', 'suggest'].includes(preset.intent)) || WANT_RECOMMEND.test(message);
  let looked = null, localSearch = false; // looked: 대화가 연결돼 있을 때 먼저 수집한 전체 자료에서 찾아본 결과
  if (API.chat && !localRecommendation) {
    // 스캔한 메뉴의 요리를 묻는 말이 아니면 수집한 전체 자료에서 먼저 찾아본다. 요리 이름 없이 낱말로만 찾는 말이면 그 결과를 카드로 보여 주고 (아래 흐름),
    // 문장으로 된 질문·요리 이름이 있는 질문·정해 둔 질문은 지금까지처럼 LangGraph 에 묻는다.
    if (!preset && !findScanned(message) && !INTENT_WORDS.some(([, re]) => re.test(message))) {
      looked = await lookupDishes(message);
      localSearch = !!looked && looked.ids.length > 0 && !looked.named && isDishSearch(message, looked.terms);
    }
  }
  if (API.chat && !localRecommendation && !localSearch) {
    const ref = looked && looked.named && looked.ids.length ? { menu: looked.ids[0] } : preset && preset.about && selectedFood && menu(selectedFood) ? { menu: selectedFood } : undefined; // 질문에 이름이 나온 요리: 답 아래에 자세히·담기 단추를 붙인다
    try { const j = await callBackend('chat', { message, language: userProfile.language, profile: userProfile, menu: [...scannedMenu, ...Object.values(catalogItems)].map(graphMenu), selected: selectedFood && menu(selectedFood) ? selectedFood : null, history: chatMessages.slice(0, -1).slice(-20).map(m => ({ role: m.role === 'ai' ? 'assistant' : 'user', content: m.role === 'user' ? userText(m) : (m.text || '') })) }); if (j.text) return { text: String(j.text), status: 'live', ...(ref ? { ref } : {}), ...(Array.isArray(j.sources) && j.sources.length ? { sources: j.sources } : {}) }; }
    catch (e) { return { text: t('chat.a.insufficient'), intent: 'insufficient' }; }
  }
  await new Promise(r => setTimeout(r, 450));
  let intent = preset && preset.intent, ref = preset && preset.demo ? { demo: preset.demo } : null, found = null;
  const amount = Number((message.replace(/[,.](?=\d{3})/g, '').match(/(\d{4,7})/) || [])[1]) || 0;
  if (!preset) {
    const kind = INTENT_WORDS.find(([, re]) => re.test(message)); intent = WANT_RECOMMEND.test(message) ? 'recommend' : kind ? kind[0] : null;
    ref = findScanned(message);
    if (!ref && intent !== 'peanut' && !(intent === 'recommend' && amount)) found = looked || await lookupDishes(message); // 스캔한 메뉴에 없으면 수집한 전체 자료에서 찾는다
    if (found && found.named && found.ids.length) {
      if (intent === 'difference' && found.ids.length >= 2) return searchAnswer(found, 2); // 두 요리를 견주는 질문: 두 요리의 자료를 나란히 보여 준다
      if (!intent || ['describe', 'howto', 'pork', 'mild'].includes(intent)) { ref = { menu: found.ids[0] }; if (intent === 'mild') intent = null; }
    }
    if (!ref && !API.live) ref = findDemo(message);
  }
  const named = !!ref, fromData = !!(ref && found); // named: 질문에 요리 이름이 있었는가. 없으면 '이 음식'을 묻는 질문에만 지금 보고 있는 요리를 쓴다.
  if (!ref && selectedFood && menu(selectedFood)) ref = { menu: selectedFood };
  if (intent === 'difference' || intent === 'peanut' || (intent === 'mild' && (preset || scannedMenu.length))) return { intent };
  if (intent === 'recommend' && (preset || amount)) { // 예산이 있는 추천: 스캔한 메뉴 안에서 조합을 찾는다
    const rec = recommendMenu(userProfile, preset ? preset.b : amount, preset ? preset.n : people)[0];
    return rec ? { intent, items: rec.items, total: rec.total } : { intent: 'recommendNone' };
  }
  const wish = readWishes(preset ? '' : message), wishy = wish.mild || wish.spicy || wish.veg || wish.cats.length || wish.foods.length || wish.avoid.length;
  if (intent === 'recommend' && !wishy && found && found.ids.length) return searchAnswer(found); // "가리비 요리 추천": 조건 낱말은 없지만 자료에서 찾은 요리가 있다
  if (!intent && !named && found && found.exact && found.ids.length && !wish.mild && !wish.spicy) return searchAnswer(found); // "라면": 쓴 말이 요리 이름 그대로면 종류 추천보다 그 이름으로 찾은 결과가 먼저
  if (intent === 'recommend' || intent === 'suggest' || intent === 'mild' || (!intent && !named && wishy)) { // 기호에 맞는 추천: 수집한 자료 안에서 고른다
    try {
      const pool = await ensurePool(), ids = suggestDishes(pool, wish, userProfile), who = { tastes: userProfile.tastes, allergies: userProfile.allergies, diet: userProfile.diet, spice: userProfile.spice };
      return ids.length ? { intent: 'suggest', ids, wish, who, pool: pool.length, status: API.live ? 'live' : undefined } : { intent: 'suggestNone', wish, who };
    } catch (e) { return { intent: 'insufficient' }; }
  }
  const status = fromData || (preset && preset.about && API.live && ref && ref.menu) ? 'live' : undefined; // about: 지금 보고 있는 요리(스캔했거나 자료에서 고른 것)에 대한 답
  if ((intent === 'howto' || intent === 'pork') && ref) return { intent, ref, status };
  if (ref && (named || (preset && preset.intent === 'describe'))) return { intent: 'describe', ref, status };
  if (found && found.ids.length) return searchAnswer(found); // 이름이 그대로 있지는 않지만 낱말로 찾은 요리들 ("가리비" → 가리비구이 …)
  return { intent: 'insufficient' };
}
/** 답변을 줄 목록으로 만든다. ko 가 붙은 줄은 직원에게 보여 주는 한국어 문장이다. */
function answerLines(a) {
  if (a.text != null) return [{ s: a.text }];
  const m = refItem(a.ref), d = m && info(m), lines = [], say = s => lines.push({ s }), sayKo = s => lines.push({ s, ko: true });
  switch (a.intent) {
    case 'difference': say(t('chat.a.difference')); break;
    case 'peanut': say(t('chat.a.peanut')); sayKo('땅콩 알레르기가 있습니다. 땅콩이나 땅콩기름이 들어가나요?'); break;
    case 'mild': { const pool = scannedMenu.length ? scannedMenu : DEMO.map(r => refItem({ demo: r[0] })); const mild = pool.filter(x => info(x) && info(x).spice === 0).map(title); say(mild.length ? t('chat.a.mild', { items: mild.join(', ') }) : t('chat.a.mildNone')); break; }
    case 'recommend': say(t('chat.a.recommend', { items: a.items.map(x => (menu(x.id) ? title(menu(x.id)) : '—') + ' × ' + x.qty).join(', '), total: money(a.total) })); break;
    case 'recommendNone': say(t('chat.a.recommendNone')); break;
    case 'suggest': case 'suggestNone': { say(a.intent === 'suggest' ? t(a.status === 'live' ? 'chat.a.suggest' : 'chat.a.suggestDemo', { n: a.pool }) : t('chat.a.suggestNone')); const items = wishLabels(a); if (items.length) say(t('chat.a.criteria', { items: items.join(', ') })); break; }
    case 'howto': say(d && d.src === 'demo' ? [1, 2, 3].map(i => `${i}. ${t('dish.' + d.id + '.step' + i)}`).join('\n') : t('chat.a.noGuide')); break;
    case 'pork': if (!d) { say(t('chat.a.insufficient')); break; } say(t(conflicts(m, { allergies: [], diet: ['noPork'] }).length ? 'chat.a.porkYes' : 'chat.a.porkNo', { dish: title(m) })); sayKo('돼지고기나 돼지고기 육수가 들어가나요?'); break;
    case 'describe': if (!d) { say(t('chat.a.insufficient')); break; } { const desc = dDesc(d).text, ing = dIngredients(d); if (desc) say(desc); if (ing.length) say(t('chat.a.ingredients', { items: ing.join(', ') })); if (d.spice != null) say(t('chat.a.spice', { n: d.spice })); else if (spiceOf(m).may) say(`${t('detail.spice')}: ${t('info.maySpicy')}`);
      const related = d.src === 'live' ? allergenKeys(m) : []; if (related.length) say(`${t('info.allergens')}: ${related.map(k => t('allergy.' + k)).join(', ')}`);
      if (!desc && !ing.length) say(t('chat.a.insufficient')); } break;
    case 'search': if (a.named) say(t('chat.a.searchNamed')); else { say(t('chat.a.search', { q: (a.terms || []).join(', '), n: a.total })); if (a.total > a.ids.length) say(t('chat.a.searchMore', { shown: a.ids.length })); } break;
    default: say(t('chat.a.insufficient'));
  }
  if (m && d && (a.intent === 'describe' || a.intent === 'pork')) {
    const c = conflicts(m); if (c.length) say(t('conflict.potential', { items: c.map(prefLabel).join(', ') }));
    if (userProfile.allergies.length || userProfile.diet.length) { say(t('chat.a.showStaff')); sayKo(restrictionKorean()); }
  }
  say(t('reminder'));
  return lines;
}
const answerHTML = a => answerLines(a).map(l => (l.ko ? `<span class="line ko" lang="ko">${esc(l.s)}</span>` : `<span class="line">${esc(l.s)}</span>`)).join('') + answerExtra(a) + sourcesHTML(a);
/** 질문 함수(RAG·LangGraph)가 답과 함께 보낸 근거를 접는 '출처' 칸으로 보여 준다: 요리 이름과 자료 이름. 파일 이름·조각 번호는 받은 자료에만 남기고 화면에는 쓰지 않는다. */
function sourcesHTML(a) {
  const seen = new Set(), lines = [];
  for (const s of a.sources || []) {
    const kind = ['menu800', 'aihub', 'recipe'].includes(s.source_type) ? s.source_type : '', key = s.menu_name + '|' + kind;
    if (!kind || !s.menu_name || seen.has(key)) continue;
    seen.add(key); lines.push(`<div><b lang="ko">${esc(s.menu_name)}</b> · ${esc(t(kind === 'menu800' ? 'detail.src.menu800' : 'chat.src.' + kind))}</div>`);
  }
  return lines.length ? `<details><summary>${esc(t('detail.sources'))}</summary>${lines.join('')}</details>` : '';
}
/** 답 아래에 붙는 것: 추천·찾기는 요리 카드, 목록의 요리를 설명한 답에는 자세히·담기 버튼 */
function answerExtra(a) {
  if (a.intent === 'suggest' || a.intent === 'search') return (a.ids || []).map(pickHTML).join('');
  const m = (a.text != null || ['describe', 'pork', 'howto'].includes(a.intent)) && a.ref && a.ref.menu ? menu(a.ref.menu) : null; // a.text: LangGraph 가 쓴 답
  return m && m.catalog ? `<div class="row">${btn(t('common.details'), `openFood('${m.id}')`, 'ghost')}${btn(t('detail.addCart'), `add('${m.id}')`, 'secondary')}</div>` : '';
}
const answerStatus = a => (a.status === 'live' ? 'live' : ['insufficient', 'recommendNone', 'suggestNone'].includes(a.intent) ? 'insufficient' : 'demo');
const userText = msg => (msg.q != null ? t('chat.q' + (msg.q + 1)) : msg.text);
function chatView() {
  const m = menu(selectedFood);
  return `<div class="row"><h1 class="grow">${esc(t('chat.title'))}</h1>${btn(t('chat.reset'), 'resetChat()', 'ghost')}</div>
<div class="card"><div class="row"><span class="avatar" aria-hidden="true"></span><div><b>${esc(t('chat.assistant'))}</b><br><small>${esc(t(API.chat ? 'chat.modeLive' : API.live ? 'chat.modeData' : 'chat.modeDemo'))}</small></div></div><hr>
${API.live ? `<span class="chip">${esc(t('chat.ctxData', { n: API.dishes }))}</span>` : ''}${scannedMenu.length ? `<span class="chip">${esc(t('chat.ctxMenu', { n: scannedMenu.length }))}</span>` : API.live ? '' : `<span class="chip">${esc(t('chat.ctxNoMenu'))}</span>`}${m ? `<span class="chip">${esc(title(m))} <button style="padding:0 4px" aria-label="${esc(t('common.remove'))}" onclick="selectedFood=null;render()">×</button></span>` : ''}${[...userProfile.allergies, ...userProfile.diet].map(x => `<span class="chip warn">${esc(prefLabel(x))}</span>`).join('')}</div>
<div class="row wrap">${QUESTIONS.map((q, i) => btn(t('chat.q' + (i + 1)), `askQuestion(${i})`, 'ghost')).join('')}</div>
<div id="messages"><div class="bubble ai">${esc(t('chat.greeting'))}</div>${chatMessages.map(msg => (msg.role === 'user' ? `<div class="bubble user">${esc(userText(msg))}</div>` : `<div class="bubble ai">${answerHTML(msg)}<details><summary>${esc(t('chat.sources', { status: t('chat.status.' + answerStatus(msg)) }))}</summary>${esc(t(msg.status === 'live' ? 'chat.modeLive' : 'chat.sourcesText'))}</details></div>`)).join('')}${chatBusy ? `<div class="bubble ai">${esc(t('chat.thinking'))} <div class="loading"></div></div>` : ''}</div>
<form class="composer" onsubmit="event.preventDefault();submitChat($('question').value)"><input id="question" aria-label="${esc(t('chat.placeholder'))}" placeholder="${esc(t('chat.placeholder'))}" autocomplete="off" maxlength="500" ${chatBusy ? 'disabled' : ''}><button aria-label="${esc(t('chat.send'))}" ${chatBusy ? 'disabled' : ''}>↑</button></form>`;
}
function resetChat() { askConfirm(t('chat.confirmClear'), () => { chatMessages = []; save(); render(); }); }
function askQuestion(i) { submitChat(null, i); }
async function submitChat(text, presetIndex, about) { // about: 화면이 대신 묻는 질문의 종류 (askAboutDish). 정해 둔 질문(QUESTIONS)과 같은 모양
  const fixed = presetIndex != null, preset = fixed ? QUESTIONS[presetIndex] : about || null; text = text == null ? '' : text.trim();
  if ((!text && !fixed) || chatBusy) return;
  chatMessages.push(fixed ? { role: 'user', q: presetIndex } : { role: 'user', text }); chatBusy = true; save(); render(); scrollChat();
  try { const answer = await sendChatMessage(fixed ? t('chat.q' + (presetIndex + 1)) : text, preset); chatMessages.push({ role: 'ai', ...answer }); save(); }
  finally { chatBusy = false; if (currentView === 'chat') { render(); scrollChat(); } }
}
/** 요리 상세의 "이 요리에 대해 AI에게 묻기": 대화 화면으로 가서 그 요리가 어떤 음식인지 바로 묻는다. (대화 화면만 열어 두면 무엇을 물어야 할지 알기 어렵다) */
function askAboutDish(id) { // id: 식사 가이드에서 고른, 주문한 요리. 없으면 지금 보고 있는 요리
  const ordered = id ? orderedItems.find(x => x.id === id) : null;
  if (id && menu(id)) selectedFood = id;
  const m = id ? menu(id) || (ordered && ordered.menu) : selectedFood && menu(selectedFood);
  go('chat');
  if (!m) return;
  if (menu(m.id)) submitChat(t('chat.askDish', { name: title(m) }), null, { intent: 'describe', about: true });
  else submitChat(t('chat.askDish', { name: title(m) })); // 주문한 뒤 메뉴판을 다시 스캔해서 그 줄이 목록에 없을 때: 이름으로 묻는다
}
function scrollChat() { const box = $('messages'); if (box && box.lastElementChild) box.lastElementChild.scrollIntoView({ block: 'nearest' }); }

// 맞춤 추천
function recommendMenu(profile, b, n) {
  const eligible = scannedMenu.filter(m => { const d = info(m); return Number.isSafeInteger(m.price) && m.price >= 0 && d && (!m.kind || m.kind === 'dish') && !needsCheck(m) && !conflicts(m, profile).length && !overSpice(m, profile); });
  const combos = []; n = Math.max(1, Math.min(8, Math.floor(n))); if (!Number.isFinite(b) || b < 0) return [];
  (function walk(start, items, total, count, score) {
    if (count === n) { combos.push({ items: [...items], total, score: score + items.length * 0.2 }); return; }
    if (combos.length > 4000) return;
    for (let i = start; i < eligible.length; i++) { const m = eligible[i]; for (let qty = 1; qty <= n - count; qty++) { const cost = total + m.price * qty; if (cost > b) break; walk(i + 1, [...items, { id: m.id, qty }], cost, count + qty, score + (profile.tastes.includes(info(m).taste) ? qty : 0)); } }
  })(0, [], 0, 0, 0);
  return combos.sort((x, y) => y.score - x.score || y.total - x.total).slice(0, 3);
}
function recommendView() {
  return `<h1>${esc(t('rec.title'))}</h1><div class="card"><label for="recPeople">${esc(t('rec.people'))}</label><input id="recPeople" type="number" min="1" max="8" value="${people}" onchange="people=Math.max(1,Math.min(8,Math.floor(+this.value)||1));this.value=people;refreshRec()">
<label for="recBudget">${esc(t('rec.budget'))}</label><input id="recBudget" type="number" min="0" step="1000" value="${budget}" oninput="budget=Math.max(0,+this.value||0);save();refreshRec()">
<label>${esc(t('settings.tastes'))}</label>${chips(TASTES, 'tastes', 'taste.')}<label>${esc(t('settings.spice'))}</label>${spiceSelect('userProfile.spice=+this.value;save();refreshRec()')}
<label>${esc(t('settings.allergies'))}</label>${chips(ALLERGIES, 'allergies', 'allergy.')}<label>${esc(t('settings.diet'))}</label>${chips(DIETS, 'diet', 'diet.')}</div>
<div class="notice">${esc(t('rec.notice'))}</div><div id="recommendations">${recHTML()}</div>`;
}
function recHTML() {
  recs = recommendMenu(userProfile, budget, people);
  if (!recs.length) return `<div class="empty">${esc(t('rec.empty'))}</div>`;
  return recs.map((r, i) => `<div class="card"><div class="eyebrow">${esc(t('rec.combo', { n: i + 1 }))}</div>${r.items.map(x => `<p>${esc(title(menu(x.id)))} × ${x.qty} <b>${money(menu(x.id).price * x.qty)}</b></p>`).join('')}<hr><h2 class="price">${money(r.total)}</h2><p>${esc(t('rec.remaining', { amount: money(budget - r.total) }))}</p><p>${esc(t('rec.why'))}</p>${r.items.some(x => spiceOf(menu(x.id)).level == null) ? `<p class="sub">${esc(t('rec.spiceUnknown'))}</p>` : ''}<span class="chip warn">${esc(t('conflict.confirm'))}</span>${btn(t('rec.addAll'), `addRec(${i})`, 'full')}</div>`).join('');
}
function refreshRec() { $('recommendations').innerHTML = recHTML(); }
function addRec(i) { const r = recs[i]; if (!r) return; r.items.forEach(x => add(x.id, x.qty, false)); save(); render(); toast(t('rec.added')); }

// 장바구니
function add(id, qty = 1, notify = true) { if (!menu(id)) return; const item = cartItems.find(x => x.id === id); if (item) item.qty += qty; else cartItems.push({ id, qty, note: '', reqs: [] }); save(); if (notify) { render(); toast(t('cart.added')); } }
const cartPriced = () => cartItems.some(x => (menu(x.id) || {}).price != null); // 가격을 아는 항목이 하나라도 있는가
const cartTotal = () => cartItems.reduce((sum, x) => sum + ((menu(x.id) || {}).price || 0) * x.qty, 0);
function changeQty(id, d) { const x = cartItems.find(c => c.id === id); if (!x) return; x.qty += d; if (x.qty <= 0) cartItems = cartItems.filter(c => c.id !== id); save(); render(); }
function clearCart() { askConfirm(t('cart.confirmClear'), () => { cartItems = []; orderNote = ''; save(); render(); }); }
function toggleReq(id, key) { const x = cartItems.find(c => c.id === id); if (!x) return; x.reqs = x.reqs || []; x.reqs = x.reqs.includes(key) ? x.reqs.filter(k => k !== key) : [...x.reqs, key]; save(); render(); }
function setNote(id, value) { const x = cartItems.find(c => c.id === id); if (x) { x.note = value; save(); } }
const budgetMessage = () => { if (!cartPriced()) return ''; const d = budget - cartTotal(); return d >= 0 ? t('cart.remaining', { amount: money(d) }) : t('cart.over', { amount: money(-d) }); };
function cartView() {
  if (!cartItems.length) return empty('cart', t('cart.empty'), t('cart.explore'), `go(scannedMenu.length?'menu':'dishes')`);
  const unknown = cartItems.some(x => (menu(x.id) || {}).price == null);
  return `<div class="row"><h1 class="grow">${esc(t('cart.title'))}</h1>${btn(t('cart.clear'), 'clearCart()', 'ghost')}</div>${cartItems.map(x => {
    const m = menu(x.id) || { ko: '' };
    return `<div class="card"><div class="row"><div class="grow"><h3>${esc(title(m))}</h3>${koName(m)}</div><button class="ghost" aria-label="${esc(t('cart.removeItem'))}" onclick="changeQty('${x.id}',-${x.qty})">×</button></div>${dishFacts(m)}
<div class="row"><b class="price grow">${money(m.price == null ? null : m.price * x.qty)}</b><button class="secondary" aria-label="${esc(t('cart.dec'))}" onclick="changeQty('${x.id}',-1)">−</button><b>${x.qty}</b><button class="secondary" aria-label="${esc(t('cart.inc'))}" onclick="changeQty('${x.id}',1)">+</button></div>
<label>${esc(t('cart.request'))}</label>${QUICK_REQUESTS.map(k => `<button class="chip ${(x.reqs || []).includes(k) ? 'on' : ''}" aria-pressed="${(x.reqs || []).includes(k)}" onclick="toggleReq('${x.id}','${k}')">${esc(t('cart.quick.' + k))}</button>`).join('')}
<input style="margin-top:8px" aria-label="${esc(t('cart.request'))}" value="${esc(x.note)}" placeholder="${esc(t('cart.requestPh'))}" oninput="setNote('${x.id}',this.value)"></div>`;
  }).join('')}
<div class="card"><label for="orderNote">${esc(t('cart.overall'))}</label><textarea id="orderNote" placeholder="${esc(t('cart.overallPh'))}" oninput="orderNote=this.value;save()">${esc(orderNote)}</textarea><label for="cartBudget">${esc(t('cart.budget'))}</label><input id="cartBudget" type="number" min="0" value="${budget}" oninput="budget=Math.max(0,+this.value||0);save();$('budgetStatus').textContent=budgetMessage()">
<hr><p>${esc(t('cart.total'))} ${unknown ? esc(t('cart.knownOnly')) : ''}</p><h1 class="price">${money(cartPriced() ? cartTotal() : null)}</h1><p id="budgetStatus">${esc(budgetMessage())}</p>${unknown ? `<div class="notice">${esc(t('cart.unknownNotice'))}</div>` : ''}</div>
<div class="stickybar">${btn(t('cart.generate'), "prepareOrder()", 'full')}</div>`;
}

// 주문 문장 (직원에게 보여 주는 글은 항상 한국어)
const noteKo = note => { const n = String(note || '').trim(); return !n ? '' : /[가-힣]/.test(n) ? n : '추가 요청 (원문): ' + n; };
/** 주문문을 만든 재료. 이 값이 달라지면(메뉴·수량·요청·알레르기·식이 제한) 받아 둔 주문문은 옛 것이다. */
const orderKey = () => JSON.stringify([cartItems.map(x => [x.id, (menu(x.id) || {}).ko, x.qty, x.reqs || [], x.note || '']), orderNote, userProfile.allergies, userProfile.diet]);
function orderMessage(items) {
  if (API.chat) return backendOrderKey === orderKey() ? backendOrder : ''; // 서버가 주문문을 만드는 동안에는 화면이 '준비 중'을 보여 준다 (orderView)
  return [items.map(x => `${(menu(x.id) || {}).ko || '메뉴'} ${KO_COUNT[x.qty] || x.qty} 개`).join(', ') + ' 주세요.',
    ...items.flatMap(x => { const ko = (menu(x.id) || {}).ko || '메뉴'; return [...(x.reqs || []).map(k => `${ko}: ${KO_REQUEST[k]}`), x.note && x.note.trim() ? `${ko}: ${noteKo(x.note)}` : '']; }),
    noteKo(orderNote), restrictionKorean()].filter(Boolean).join('\n');
}
function orderView() {
  if (!cartItems.length) return empty('cart', t('order.empty'), t('cart.title'), "go('cart')");
  if (API.chat && backendOrderKey !== orderKey()) { refreshOrder(); return `<div class="eyebrow">${esc(t('order.eyebrow'))}</div><h1>${esc(t('order.title'))}</h1><div class="card"><p class="muted">${esc(t('chat.thinking'))}…</p></div>`; }
  return `<div class="eyebrow">${esc(t('order.eyebrow'))}</div><h1>${esc(t('order.title'))}</h1><div class="card"><div class="staff" lang="ko" style="font-size:25px;padding:5px">${esc(orderMessage(cartItems))}</div><hr>
<h3>${esc(t('order.summary'))}</h3><p class="sub">${esc(t('order.infoTitle'))}</p>${cartItems.map(x => `<div class="kv"><b>${esc(title(menu(x.id)))} × ${x.qty}</b> ${koName(menu(x.id))}${[...(x.reqs || []).map(k => t('cart.quick.' + k)), x.note].filter(Boolean).map(s => `<br><small>· ${esc(s)}</small>`).join('')}${dishFacts(menu(x.id))}</div>`).join('')}
${orderNote ? `<p>${esc(orderNote)}</p>` : ''}<p>${[...userProfile.allergies, ...userProfile.diet].map(x => `<span class="chip warn">${esc(prefLabel(x))}</span>`).join('')}</p><h2 class="price">${money(cartPriced() ? cartTotal() : null)}</h2><small>${esc(t('order.small'))}</small></div>
<div class="two">${btn(t('order.copy'), 'copyKorean()', 'secondary')}${btn(t('order.audio'), 'playAudio()', 'secondary')}</div><div class="stack" style="margin-top:10px">${btn(t('order.show'), 'showStaff()', 'ghost')}${btn(t('order.placed'), 'placedOrder()')}</div><p class="muted" style="margin-top:12px">${esc(t('reminder'))}</p><div class="notice">${esc(t('order.notice'))}</div>`; // reminder: 손님에게 하는 안내는 손님의 언어로, 직원에게 보여 주는 글 밖에 둔다
}
async function copyKorean() {
  const s = orderMessage(cartItems);
  try { if (!navigator.clipboard) throw Error(); await navigator.clipboard.writeText(s); toast(t('order.copied')); }
  catch (e) { modal(`<h2>${esc(t('order.copyManual'))}</h2><textarea rows="8" readonly lang="ko" onfocus="this.select()">${esc(s)}</textarea>${btn(t('common.close'), 'closeModal()', 'full')}`); }
}
function playAudio() {
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) return toast(t('order.noAudio'));
  const voices = speechSynthesis.getVoices(), v = voices.find(x => x.lang.toLowerCase().startsWith('ko'));
  if (voices.length && !v) return toast(t('order.noVoice'));
  const u = new SpeechSynthesisUtterance(orderMessage(cartItems)); u.lang = 'ko-KR'; if (v) u.voice = v; u.rate = 0.85; u.onerror = () => toast(t('order.audioError')); speechSynthesis.cancel(); speechSynthesis.speak(u);
}
function showStaff() { modal(`<div class="staff" lang="ko">${esc(orderMessage(cartItems))}</div>${btn(t('common.close'), 'closeModal()', 'full')}`); document.querySelector('.overlay').style.background = '#fff'; document.querySelector('.modal').style.width = '100%'; }
function placedOrder() { orderedItems = cartItems.map(x => ({ ...x, menu: { ...menu(x.id) } })); cartItems = []; orderNote = ''; save(); go('guide'); }

// 식사 가이드
function guideView() {
  if (!orderedItems.length) return empty('guide', t('guide.empty'), t('cart.explore'), `go(scannedMenu.length?'menu':'dishes')`) + btn(t('nav.chat'), "go('chat')", 'secondary full');
  return `<h1>${esc(t('guide.title'))}</h1><p class="muted">${esc(t('guide.sub'))}</p>${orderedItems.map(item => {
    const m = item.menu, d = info(m), demo = d && d.src === 'demo';
    return `<div class="card">${pic(d)}<h2 style="margin-top:12px">${esc(title(m))} × ${item.qty}</h2><h3>${esc(t('guide.howto'))}</h3>${demo ? [1, 2, 3].map(i => `<div class="step"><b>${i}</b><span>${esc(t('dish.' + d.id + '.step' + i))}</span></div>`).join('') : `<p>${esc(t('guide.noGuide'))}</p>`}<hr>
<h3>${esc(t('guide.sauce'))}</h3><p>${esc(demo ? t('sauce.' + d.sauce) : t('guide.askStaffSauce'))}</p><h3>${esc(t('guide.side'))}</h3><p>${esc(demo ? t('side.' + d.side) : t('guide.sideVaries'))}</p>
<h3>${esc(t('guide.culture'))}</h3><p>${esc(t('guide.cultureText'))}</p><h3>${esc(t('guide.reminders'))}</h3>${warning(m)}<p class="muted">${esc(t('reminder'))}</p>${demo ? `<details><summary>${esc(t('detail.sourcesDemo'))}</summary>${esc(t('guide.sourcesText'))}</details>` : ''}<div class="stack" style="margin-top:14px">${btn(t('detail.askAI'), `askAboutDish('${m.id}')`, 'full')}</div></div>`;
  }).join('')}`; // 주문한 요리마다 "이 요리에 대해 AI에게 묻기": 누르면 그 요리를 바로 묻는다 (요리를 정하지 않은 단추는 빈 대화 화면만 열었다)
}

document.documentElement.style.setProperty('--hosts', `url("${ART_HOSTS}")`);
render();
probe();

function graphMenu(m) { return { ...m, text: m.ko, dishes: dishesOf(m).map(d => d.ko), parts: m.parts || [] }; }

/** 서버(Order Node)에서 지금 장바구니·설정에 맞는 주문문을 받아 둔다. 받았으면(또는 이미 받아 둔 것이 맞으면) true, 못 받았으면 알리고 false. */
async function loadOrder() {
  if (!API.chat) return true;
  const key = orderKey();
  if (backendOrderKey === key && backendOrder) return true;
  try {
    const j = await callBackend('chat', { request_type: 'order', message: '', language: userProfile.language,
      profile: userProfile, menu: [...scannedMenu, ...Object.values(catalogItems)].map(graphMenu), cart: cartItems, note: orderNote });
    if (!j.text) throw Error('empty order');
    backendOrder = String(j.text); backendOrderKey = key; return true;
  } catch (e) { backendOrder = ''; backendOrderKey = ''; toast(t('scan.err.network')); return false; }
}
async function prepareOrder() { if (await loadOrder()) go('order'); }
/** 주문 화면을 열었는데 받아 둔 주문문이 지금과 다를 때 (설정을 바꾸고 돌아옴, 새로고침): 다시 받아서 그린다. 못 받으면 장바구니로 돌아간다. */
async function refreshOrder() {
  if (orderLoading) return;
  orderLoading = true; const ok = await loadOrder(); orderLoading = false;
  if (currentView !== 'order') return;
  if (ok) render(); else go('cart', true);
}
