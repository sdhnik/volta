// Плеєр Volta: один <audio>, що грає сегменти плейлиста по черзі (див. timeline.js).
// Паузи теж звучать (тиша з файлу), тож на заблокованому екрані звук не переривається,
// а Media Session показує керування й ловить кнопки навушників.
// Наступний файл готуємо заздалегідь: при вимкненому екрані Android пригальмовує сторінку,
// і якщо між кінцем одного файлу й стартом наступного є очікування (кеш, blob), звук зупиняється.
// Тож перемикання на наступний сегмент іде синхронно в обробнику 'ended', а окремий
// елемент з тишею по колу тримає сторінку «такою, що грає» навіть у ці мілісекунди.

import { playableUrl } from './offline.js';
import { getRate, saveLessonSnap, setRate, updateWalk } from './store.js';
import { syncNow } from './sync.js';
import { cueAt, saveStoryPos } from './story.js';

// Відправити прогрес одразу: на заблокованому екрані таймери гальмують, тож без затримки
const syncNowSafe = () => syncNow({ keepalive: document.visibilityState === 'hidden' });

const LT_BACK = 15; // «назад» в уроці LT відмотує стільки секунд
const ITEM_GRACE = 1.5; // «назад» на самому початку слова стосується попереднього
// LT записаний значно тихіше за озвучку Volta (RMS −35 дБ проти −23 дБ), тож підсилюємо його (×4.5 ≈ +13 дБ),
// а лімітер не дає звуку хрипіти на піках.
const LT_GAIN = 4.5;

class Engine {
  constructor() {
    this.audio = new Audio();
    this.audio.preload = 'auto';
    this.audio.crossOrigin = 'anonymous'; // інакше Web Audio не отримає звук з сервера LT
    this.gain = null;
    this.session = null; // { date, slot, lesson, parts }
    this.pi = 0;
    this.si = 0;
    this.playing = false;
    this.error = null;
    this.token = 0;
    this.urls = new Map(); // src → готовий URL (blob: з кешу або мережевий)
    this.keep = new Audio('./audio/ui/silence-5.mp3');
    this.keep.loop = true;
    this.keep.preload = 'auto';
    this.listeners = new Set();
    this.refreshing = null; // проміс перечитування плейлистів (app.jsx)
    this.lastTick = 0;
    this.lastSave = 0;

    const a = this.audio;
    a.addEventListener('ended', () => this.advance());
    a.addEventListener('timeupdate', () => this.onTime());
    a.addEventListener('play', () => this.setPlaying(true));
    a.addEventListener('pause', () => {
      if (!a.ended) this.setPlaying(false);
    });
    a.addEventListener('error', () => this.onError());
    // нове джерело зупиняє елемент без події pause
    a.addEventListener('emptied', () => {
      if (!this.wantPlay && this.playing) this.setPlaying(false);
    });
    a.addEventListener('loadedmetadata', () => {
      const seg = this.seg;
      if (seg?.external && isFinite(a.duration)) this.fixDuration(seg, a.duration);
    });
    this.setupMediaSession();
  }

  // ---- стан ----
  get part() {
    return this.session?.parts[this.pi];
  }
  get seg() {
    return this.part?.segs[this.si];
  }
  get partPos() {
    const s = this.seg;
    return s ? s.start + Math.min(this.audio.currentTime || 0, s.dur) : 0;
  }
  get item() {
    return this.seg?.item ?? -1;
  }
  get rate() {
    return getRate(this.part?.type || 'words');
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
  emit() {
    this.listeners.forEach((l) => l());
  }

  // Підсилення гучності через Web Audio. Створюється на першому Play (потрібен дотик користувача).
  setupGain() {
    if (this.gain || this.gainFailed) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      const ctx = new Ctx();
      const src = ctx.createMediaElementSource(this.audio);
      const gain = ctx.createGain();
      const limiter = ctx.createDynamicsCompressor();
      limiter.threshold.value = -3;
      limiter.knee.value = 0;
      limiter.ratio.value = 20;
      limiter.attack.value = 0.003;
      limiter.release.value = 0.1;
      src.connect(gain).connect(limiter).connect(ctx.destination);
      this.ctx = ctx;
      this.gain = gain;
      this.applyGain();
    } catch (e) {
      this.gainFailed = true;
      console.warn('підсилення недоступне', e);
    }
  }
  applyGain() {
    if (!this.gain) return;
    if (this.ctx.state === 'suspended') this.ctx.resume();
    this.gain.gain.value = this.seg?.role === 'lt' ? LT_GAIN : this.seg?.gain || 1;
  }

  // ---- завантаження ----
  load(session, startPart = null, autoplay = false) {
    const same = this.session && this.session.date === session.date && this.session.slot === session.slot;
    if (same && startPart === null) {
      this.session = { ...session, parts: session.parts };
      this.emit();
      return;
    }
    this.session = session;
    const pos = session.walk?.position;
    if (startPart !== null) this.startAt(startPart, 0, 0, autoplay);
    else if (pos && pos.part < session.parts.length && !session.walk?.ended) this.startAt(pos.part, pos.seg, pos.t, false);
    else this.startAt(0, 0, 0, false);
  }

  // Плейлисти перечитано (повернення в застосунок). Якщо урок переписали чи прогулянку почато
  // заново, а зараз нічого не грає, беремо новий; інакше лишаємо як є.
  refresh(sessions) {
    const s = this.session;
    if (!s || this.playing || this.wantPlay) return;
    const n = sessions[s.slot];
    if (!n || n.date !== s.date) return;
    if (n.key === s.key && !(s.walk?.started && !n.walk?.started)) return;
    this.session = null;
    this.load(n);
  }

  startAt(pi, si, offset, autoplay) {
    // частини без звуку пропускаємо
    while (pi < this.session.parts.length && !this.session.parts[pi].segs.length) pi++;
    if (pi >= this.session.parts.length) return this.finish();
    this.pi = pi;
    this.si = Math.min(si, this.part.segs.length - 1);
    this.error = null;
    this.done = false;
    if (this.si === 0 && offset === 0 && autoplay && !this.noWrite) this.markPart('partial');
    return this.playSeg(offset, autoplay);
  }

  // Чекаємо на перечитування плейлистів не довше 3,5 с, далі граємо те, що вже є
  waitRefresh() {
    if (!this.refreshing) return Promise.resolve();
    return Promise.race([this.refreshing, new Promise((r) => setTimeout(r, 3500))]);
  }

  // Урок не на сьогодні (?date=… для перегляду): лише дивитись, щоб перевірка не писала прогрес.
  // Грає тільки сьогоднішній урок і ?date=sample.
  get locked() {
    return !!this.session?.locked;
  }
  // Аудіоісторія (#/story): грає, але в прогрес, картки й статистику нічого не пише. Своє місце пам'ятає лише телефон
  get noWrite() {
    return this.locked || !!this.session?.replay;
  }
  lockedNote() {
    this.error = 'Цей урок не на сьогодні: його можна лише переглянути. Для перевірки відкрий ?date=sample';
    this.emit();
  }

  async playSeg(offset = 0, autoplay = true) {
    if (autoplay && this.locked) {
      autoplay = false;
      this.lockedNote();
    }
    const token = ++this.token;
    // поки файл готується, play() лише запамʼятовує бажання грати (wantPlay)
    this.loading = true;
    this.wantPlay = autoplay;
    const seg = this.seg;
    if (!seg?.src) {
      this.loading = false;
      this.error = seg?.role === 'lt' ? 'Урок LT недоступний: немає звʼязку з сервером LT' : (seg?.role === 'media' || seg?.role === 'story' || seg?.me) ? 'Трек недоступний: потрібен інтернет і токен з доступом до volta-media' : seg?.external ? 'Епізод недоступний' : 'Немає файлу';
      this.emit();
      if (autoplay) setTimeout(() => token === this.token && this.nextPart(false), 2500);
      return;
    }
    // готовий URL беремо без await, щоб старт ішов у тому ж обробнику, що й кінець попереднього файлу
    const url = this.urls.get(seg.src) || (await this.resolve(seg.src));
    if (token === this.token) this.loading = false;
    if (token !== this.token) return;
    if (!url) {
      this.urls.delete(seg.src);
      this.error = (seg.role === 'media' || seg.role === 'story' || seg.me) ? 'Трек недоступний: потрібен інтернет і токен з доступом до volta-media' : 'Немає файлу';
      this.emit();
      if (autoplay) setTimeout(() => token === this.token && this.nextPart(false), 2500);
      return;
    }
    const a = this.audio;
    const r = seg.kind === 'cue' ? 1 : this.rate;
    a.defaultPlaybackRate = r;
    a.src = url;
    a.playbackRate = r;
    this.applyGain();
    if (offset > 0) {
      const seek = () => {
        a.currentTime = offset;
      };
      if (a.readyState >= 1) seek();
      else a.addEventListener('loadedmetadata', seek, { once: true });
    }
    this.updateMetadata();
    this.savePosition();
    this.emit();
    if (this.wantPlay && seg.role === 'hint') this.markHinted(seg);
    if (this.wantPlay) {
      try {
        await a.play();
      } catch (e) {
        if (e.name !== 'AbortError') console.warn(e);
      }
    }
    this.prepareNext(token);
  }

  async resolve(src) {
    if (this.urls.has(src)) return this.urls.get(src);
    const url = await playableUrl(src);
    if (!url) return null;
    if (this.urls.has(src)) {
      if (url.startsWith('blob:')) URL.revokeObjectURL(url);
      return this.urls.get(src);
    }
    this.urls.set(src, url);
    return url;
  }

  // сегмент, що гратиме після поточного (наступний у частині або перший у наступній)
  nextSeg() {
    const p = this.part;
    if (!p) return null;
    if (this.si + 1 < p.segs.length) return p.segs[this.si + 1];
    for (let i = this.pi + 1; i < this.session.parts.length; i++) {
      if (this.session.parts[i].segs.length) return this.session.parts[i].segs[0];
    }
    return null;
  }

  async prepareNext(token) {
    const next = this.nextSeg();
    if (next?.src) {
      try {
        await this.resolve(next.src);
      } catch (e) {
        console.warn(e);
      }
    }
    if (token !== this.token) return;
    // лишаємо в памʼяті службові звуки (тиша, тік) і поточний/наступний файл
    const keep = new Set([this.seg?.src, this.nextSeg()?.src]);
    for (const [src, url] of this.urls) {
      if (keep.has(src) || src.includes('/audio/ui/')) continue;
      this.urls.delete(src);
      if (url.startsWith('blob:')) setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }

  advance() {
    if (!this.session) return;
    if (this.si + 1 < this.part.segs.length) {
      this.si++;
      this.playSeg();
    } else {
      this.markPart('done');
      if (this.isCoreEnd(this.pi)) this.markFinished();
      if (this.pi + 1 < this.session.parts.length) this.startAt(this.pi + 1, 0, 0, true);
      else this.finish();
    }
  }

  // остання частина ядра: далі лише бонус (або нічого)
  isCoreEnd(pi) {
    const parts = this.session?.parts || [];
    return !!parts[pi] && !parts[pi].bonus && parts.slice(pi + 1).every((p) => p.bonus);
  }

  finish() {
    this.audio.pause();
    this.setPlaying(false);
    this.markFinished(true);
    this.pi = Math.max(0, this.session.parts.length - 1);
    this.si = Math.max(0, (this.part?.segs.length || 1) - 1);
    this.done = true;
    this.emit();
  }

  // ---- керування ----
  play() {
    // плейлисти саме перечитуються (повернення в застосунок): граємо вже оновлений урок
    if (this.refreshing) {
      this.setupGain();
      const job = this.refreshing;
      return this.waitRefresh().then(() => {
        if (this.refreshing === job) this.refreshing = null;
        this.play();
      });
    }
    if (!this.session) return;
    if (this.locked) return this.lockedNote();
    this.setupGain();
    if (this.loading) {
      this.wantPlay = true;
      return;
    }
    if (this.done) {
      this.done = false;
      return this.startAt(0, 0, 0, true);
    }
    if (!this.audio.src || this.error) return this.playSeg(this.audio.currentTime || 0);
    this.audio.play().catch((e) => console.warn(e));
  }
  pause() {
    this.wantPlay = false;
    this.audio.pause();
    this.savePosition(true);
    syncNowSafe(); // пауза біля офісу: ранок має дійти до репо до денного запуску
  }
  toggle() {
    this.playing ? this.pause() : this.play();
  }

  seekPart(pos) {
    const p = this.part;
    if (!p) return;
    pos = Math.max(0, Math.min(pos, p.dur - 0.1));
    const si = p.segs.findIndex((s) => pos >= s.start && pos < s.start + s.dur);
    this.si = si < 0 ? p.segs.length - 1 : si;
    this.playSeg(pos - this.seg.start, this.playing);
  }
  seekBy(delta) {
    this.seekPart(this.partPos + delta);
  }

  gotoPart(pi) {
    if (pi !== this.pi && this.part && !this.isPartDone(this.pi)) this.markPart('skipped');
    this.done = false;
    this.startAt(pi, 0, 0, true);
  }

  gotoItem(item, pi = this.pi) {
    if (pi !== this.pi) this.pi = pi;
    const si = this.part.segs.findIndex((s) => s.item === item);
    if (si < 0) return;
    this.si = si;
    this.done = false;
    this.playSeg(0, true);
  }

  // «Назад» на навушниках і кнопка «Ще раз»: повтор і лічильник повторів. Це не самооцінка.
  replayHard() {
    const p = this.part;
    const seg = this.seg;
    if (!p || !seg) return;
    if (seg.role === 'lt') {
      this.markHard({ t: Math.round(this.partPos) });
      return this.seekBy(-LT_BACK);
    }
    // в аудіоісторії «назад» під час запитання (або одразу після нього) повторює запитання
    if (seg.role === 'story') {
      const i = cueAt(p.scene, this.audio.currentTime || 0);
      if (i < 0) return this.seekBy(-LT_BACK);
      return this.seekPart(seg.start + Math.max(0, p.scene.cues[i].start - 0.3));
    }
    // у подкасті «назад» лише відмотує
    if (seg.external) return this.seekBy(-LT_BACK);
    let item = seg.item;
    if (item >= 0) {
      const first = p.segs.findIndex((s) => s.item === item);
      const inItem = this.partPos - p.segs[first].start;
      if (inItem < ITEM_GRACE && item > 0) item--;
    } else {
      // інтро частини: повтор з початку частини
      this.si = 0;
      return this.playSeg(0, true);
    }
    // для діалогу повторюємо репліку в тому ж проході (повільно чи нормально)
    const pass = seg.pass;
    let si = p.segs.findIndex((s) => s.item === item && (pass === undefined || s.pass === pass));
    if (si < 0) si = p.segs.findIndex((s) => s.item === item);
    // тік перед словом не повторюємо
    if (p.segs[si]?.kind === 'cue') si++;
    this.markHard({ item });
    this.si = si;
    this.playSeg(0, true);
  }

  nextPart(markSkipped = true) {
    if (!this.session) return;
    if (this.session.replay) return markSkipped ? undefined : this.pause(); // серія одна: збій мережі не має її «дослухати»
    if (markSkipped && !this.isPartDone(this.pi)) this.markPart('skipped');
    if (this.isCoreEnd(this.pi)) this.markFinished();
    if (this.pi + 1 < this.session.parts.length) this.startAt(this.pi + 1, 0, 0, true);
    else this.finish();
  }

  cycleRate() {
    const steps = [0.8, 0.9, 1, 1.1, 1.2];
    const next = steps[(steps.indexOf(this.rate) + 1) % steps.length] || 1;
    setRate(this.part?.type || 'words', next);
    if (this.seg?.kind !== 'cue') this.audio.playbackRate = next;
    this.audio.defaultPlaybackRate = next;
    this.emit();
  }

  // ---- події ----
  setPlaying(v) {
    this.playing = v;
    if (v) this.keep.play().catch(() => {});
    else this.keep.pause();
    const s = this.session;
    if (v && this.locked) {
      this.audio.pause();
      return this.lockedNote();
    }
    if (v && s && !s.replay && !s.walk?.started) {
      saveLessonSnap(s.date, s.slot, s.lesson);
      s.walk = updateWalk(s.date, s.slot, (w) => {
        w.started = new Date().toISOString();
        w.lesson = s.lesson.title;
        w.lessonKey = s.key;
        if (s.sourceDate && s.sourceDate !== s.date) w.source = s.sourceDate;
      });
      if (this.si === 0) this.markPart('partial');
    }
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = v ? 'playing' : 'paused';
    this.emit();
  }

  onTime() {
    const now = performance.now();
    if (now - this.lastTick > 250) {
      // скільки реально прослухано в частині
      if (this.playing && this.lastTick && this.part && !this.noWrite) {
        this.heard = (this.heard || 0) + Math.min(1, (now - this.lastTick) / 1000);
      }
      this.lastTick = now;
      this.updatePosition();
      this.emit();
    }
    if (now - this.lastSave > 5000) this.savePosition(true);
  }

  onError() {
    const seg = this.seg;
    console.warn('помилка відтворення', seg?.src, this.audio.error);
    if (!seg) return;
    if (seg.external) {
      this.error = seg.role === 'lt' ? 'Урок LT не грає: перевір інтернет' : (seg.role === 'media' || seg.role === 'story' || seg.me) ? 'Трек не грає: перевір інтернет' : 'Епізод не грає: перевір інтернет';
      this.emit();
      // прогулянка не стоїть: якщо за кілька секунд нічого не змінилось, переходимо до наступної частини
      const token = this.token;
      if (this.wantPlay || this.playing) setTimeout(() => token === this.token && this.error && this.nextPart(false), 4000);
      return;
    }
    // зламаний файл фрази не повинен зупиняти прогулянку
    setTimeout(() => this.advance(), 300);
  }

  fixDuration(seg, real) {
    const p = this.part;
    const delta = real - seg.dur;
    if (Math.abs(delta) < 0.5) return;
    seg.dur = real;
    let t = 0;
    for (const s of p.segs) {
      s.start = t;
      t += s.dur;
    }
    p.dur = t;
    this.emit();
  }

  // ---- прогрес ----
  isPartDone(pi) {
    const p = this.session?.parts[pi];
    return p && this.session.walk?.parts?.[p.id]?.status === 'done';
  }

  markPart(status) {
    if (this.noWrite) return; // перегляд іншої дати й аудіоісторія нічого не записують
    const s = this.session;
    const p = this.part;
    if (!s || !p) return;
    const heard = Math.round(this.heard || 0);
    this.heard = 0;
    s.walk = updateWalk(s.date, s.slot, (w) => {
      const prev = w.parts[p.id] || {};
      if (prev.status === 'done' && status !== 'done') return;
      // reached −1: частину почато, але жодного слова ще не чули (вступ)
      w.parts[p.id] = { status, heard: (prev.heard || 0) + heard, reached: prev.reached ?? -1, ...(p.lt ? { lt: p.lt.lesson } : {}), ...(p.media ? { media: p.media.tracks ? p.media.tracks.map((t) => t.src) : p.media.src } : {}) };
    });
    // кожна пройдена чи пропущена частина одразу йде в репо
    if (status !== 'partial') syncNowSafe();
  }

  // finished: пройдено ядро (бонус може грати далі, позиція зберігається);
  // ended: дограно до кінця, позицію прибираємо, наступний Play почне спочатку
  markFinished(ended = false) {
    if (this.session?.replay && ended) saveStoryPos(this.session.date, { t: 0, done: true });
    if (this.noWrite) return; // перегляд іншої дати й аудіоісторія нічого не записують
    const s = this.session;
    if (!s) return;
    s.walk = updateWalk(s.date, s.slot, (w) => {
      w.finished ||= new Date().toISOString();
      if (ended) {
        w.ended ||= new Date().toISOString();
        delete w.position;
      }
    });
    syncNowSafe();
  }

  markHard({ item, t }) {
    if (this.noWrite) return; // перегляд іншої дати й аудіоісторія нічого не записують
    const s = this.session;
    const p = this.part;
    const src = item >= 0 ? (p.items || p.lines || [])[item] : null;
    s.walk = updateWalk(s.date, s.slot, (w) => {
      const same = w.hard.find((h) => h.part === p.id && h.item === item && item !== undefined);
      if (same) same.count = (same.count || 1) + 1;
      else
        w.hard.push({
          part: p.id,
          ...(item !== undefined ? { item, el: src?.el, uk: src?.uk } : { t }),
          at: new Date().toISOString(),
        });
    });
    this.flash = Date.now();
    this.emit();
  }

  // Підказка справді прозвучала: перевірка спитає про це слово трьома відповідями (sync.js, asksAnswer)
  markHinted(seg) {
    if (this.noWrite) return;
    const s = this.session;
    s.walk = updateWalk(s.date, s.slot, (w) => {
      (w.hinted ||= {})[`${this.part.id}:${seg.item}`] = true;
    });
  }

  isHard(item, pi = this.pi) {
    const p = this.session?.parts[pi];
    return !!this.session?.walk?.hard?.some((h) => h.part === p?.id && h.item === item);
  }

  savePosition(withHeard = false) {
    if (this.session?.replay) {
      this.lastSave = performance.now();
      if (!this.done && this.audio.currentTime > 0) saveStoryPos(this.session.date, { t: Math.round(this.audio.currentTime) });
      return;
    }
    if (this.noWrite) return; // перегляд іншої дати й аудіоісторія нічого не записують
    const s = this.session;
    if (!s || this.done) return;
    this.lastSave = performance.now();
    const p = this.part;
    const item = this.seg?.item ?? -1;
    s.walk = updateWalk(s.date, s.slot, (w) => {
      if (w.ended) return;
      w.position = { part: this.pi, seg: this.si, t: Math.round(this.audio.currentTime || 0) };
      // до якого слова чи репліки дійшли: картки рахуються лише до нього (sync.js, heardItem)
      if (p && item >= 0 && (this.playing || this.wantPlay) && !(w.parts[p.id]?.reached >= item)) w.parts[p.id] = { status: 'partial', ...w.parts[p.id], reached: item };
      if (withHeard && p && this.heard) {
        const prev = w.parts[p.id] || { status: 'partial' };
        w.parts[p.id] = { ...prev, heard: (prev.heard || 0) + Math.round(this.heard) };
        this.heard = 0;
      }
    });
  }

  // ---- Media Session: екран блокування й навушники ----
  setupMediaSession() {
    if (!('mediaSession' in navigator)) return;
    const ms = navigator.mediaSession;
    const on = (a, f) => {
      try {
        ms.setActionHandler(a, f);
      } catch {}
    };
    on('play', () => this.play());
    on('pause', () => this.pause());
    on('previoustrack', () => this.replayHard());
    on('nexttrack', () => this.nextPart());
    on('seekto', (d) => this.seekPart(d.seekTime));
  }

  nowText() {
    const p = this.part;
    const seg = this.seg;
    if (!p) return '';
    if (seg?.item >= 0) {
      const it = (p.items || p.lines || [])[seg.item];
      if (it) return p.type === 'dialogue' || p.type === 'exam' ? it.el : `${it.uk} → ${it.el}`;
    }
    return p.title;
  }

  updateMetadata() {
    if (!('mediaSession' in navigator) || !this.session) return;
    const title = this.nowText();
    if (title === this.lastMetaTitle) return;
    this.lastMetaTitle = title;
    const slot = this.session.replay ? 'Η Σκιά' : this.session.slot === 'am' ? 'Ранок' : 'Вечір';
    navigator.mediaSession.metadata = new MediaMetadata({
      title,
      artist: `Volta · ${slot} · ${this.part.title}`,
      album: this.session.lesson.title,
      artwork: [
        { src: new URL('./icons/icon-192.png', location.href).href, sizes: '192x192', type: 'image/png' },
        { src: new URL('./icons/icon-512.png', location.href).href, sizes: '512x512', type: 'image/png' },
      ],
    });
  }

  updatePosition() {
    if (!('mediaSession' in navigator) || !this.part) return;
    try {
      navigator.mediaSession.setPositionState({
        duration: Math.max(this.part.dur, this.partPos + 0.1),
        position: this.partPos,
        playbackRate: this.audio.playbackRate || 1,
      });
    } catch {}
  }
}

export const engine = new Engine();
window.voltaEngine = engine; // для перевірки з консолі
