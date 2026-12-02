/* /luts: джерело трафіку, події для статистики бота, слайдер, прилипла кнопка. Без бібліотек. */
(() => {
  const el = document.currentScript, EVENT = el.dataset.event, BOT = el.dataset.bot;
  const ok = /^[A-Za-z0-9_-]{1,40}$/;
  const cookie = (k) => (document.cookie.match(new RegExp("(?:^|; )" + k + "=([^;]*)")) || [])[1] || "";
  const setCookie = (k, v) => { try { document.cookie = `${k}=${v}; max-age=${90 * 86400}; path=/; SameSite=Lax`; } catch (e) {} };

  // Перше джерело запам'ятовуємо на 90 днів (першим виграє ?src=, далі — cookie).
  const q = new URLSearchParams(location.search).get("src");
  let src = cookie("bmc_src");
  if (!src && q && ok.test(q)) { src = q.toLowerCase(); setCookie("bmc_src", src); }
  let vid = cookie("bmc_vid");
  if (!vid) {
    const a = new Uint8Array(9); (crypto || window.msCrypto).getRandomValues(a);
    vid = Array.from(a, (b) => (b % 36).toString(36)).join("") + "x";
    setCookie("bmc_vid", vid);
  }

  const slug = document.body.dataset.slug || "";
  const send = (type, s) => {
    try { navigator.sendBeacon(EVENT, JSON.stringify({ type, vid, src: src || undefined, slug: /^[a-z0-9][a-z0-9_-]{0,40}$/.test(s) ? s : undefined })); } catch (e) {}
  };
  send("view", slug);

  // Живі деталі. Усе вимикається при «зменшити рух» у системі.
  const noMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!noMotion && "IntersectionObserver" in window) {
    // Плавна поява блоків при скролі. Ховаємо лише те, що ще нижче екрана, тож нічого не блимає при завантаженні.
    const items = document.querySelectorAll(".sec-head, .pack-row, .single, .steps li, .faq, .foot-top > *");
    const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("rv-in"); seen.unobserve(e.target); }
    }), { rootMargin: "0px 0px -8% 0px" });
    items.forEach((node) => {
      if (node.getBoundingClientRect().top < innerHeight) return;
      const row = node.parentElement ? Array.prototype.indexOf.call(node.parentElement.children, node) % 3 : 0;
      node.style.setProperty("--rv-delay", `${row * 70}ms`);
      node.classList.add("rv");
      seen.observe(node);
    });
    // «6 000+»: число набігає від нуля, коли видно панель.
    const num = document.querySelector(".st-ver bdi");
    const target = num && parseInt(num.textContent.replace(/\D/g, ""), 10);
    if (target) {
      const fmt = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0") + "+";
      const run = () => {
        const t0 = performance.now(), dur = 1400;
        const step = (now) => {
          const k = Math.min(1, (now - t0) / dur), eased = 1 - Math.pow(1 - k, 3);
          num.textContent = fmt(Math.round(target * eased / 100) * 100);
          if (k < 1) requestAnimationFrame(step); else num.textContent = fmt(target);
        };
        requestAnimationFrame(step);
      };
      const io = new IntersectionObserver((e) => { if (e[0].isIntersecting) { io.disconnect(); run(); } });
      io.observe(num);
    }
  }

  // Живі сповіщення: лише справжні події бота (покупки за Stars і отримання Starter), без імен.
  // Картка тримається ~12 с, під нею повільно спливає шкала часу (під курсором пауза), потім м'яко змінюється наступною.
  // Кожна третя — покупка, якщо вони є. Хрестик вимикає сповіщення до кінця сесії.
  const live = document.getElementById("live");
  if (live && EVENT && !sessionStorage.getItem("bmc_live_off")) {
    const d = live.dataset, titles = JSON.parse(d.titles || "{}"), HOLD = 12000, GAP = 1400;
    const freeLines = JSON.parse(d.freeLines || "[]").map((t) => t.replace("{n}", d.starterN));
    const rtf = window.Intl && Intl.RelativeTimeFormat ? new Intl.RelativeTimeFormat(d.lang, { numeric: "auto" }) : null;
    const ago = (at) => {
      const sec = Math.max(60, Date.now() / 1000 - at);
      if (!rtf) return "";
      if (sec < 3600) return rtf.format(-Math.round(sec / 60), "minute");
      if (sec < 86400) return rtf.format(-Math.round(sec / 3600), "hour");
      return rtf.format(-Math.round(sec / 86400), "day");
    };
    fetch(EVENT.replace(/\/public\/event$/, "/public/activity.json"), { mode: "cors", cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { events: [] }))
      .then(({ events }) => {
        const ok = (events || []).filter((e) => e.kind === "free" || titles[e.slug]);
        if (!ok.length) return;
        const buys = ok.filter((e) => e.kind === "buy"), frees = ok.filter((e) => e.kind === "free");
        let n = 0, bi = 0, fi = 0, timer = 0, left = HOLD, started = 0, stopped = false;
        const pick = () => {
          const wantBuy = buys.length && (!frees.length || n % 3 === 2);
          n++;
          return wantBuy ? buys[bi++ % buys.length] : frees[fi++ % frees.length];
        };
        // Картка як сповіщення iOS: рідке скло, зверху назва «застосунку» й час, тонкий хрестик усередині праворуч.
        const card = document.createElement("div"), link = document.createElement("a"), close = document.createElement("button"), bar = document.createElement("i");
        card.className = "live-card"; link.className = "live-link"; bar.className = "live-bar";
        close.type = "button"; close.className = "live-x"; close.setAttribute("aria-label", d.close);
        close.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';
        card.append(link, close, bar);
        live.append(card);
        live.hidden = false;
        const render = (e) => {
          const buy = e.kind === "buy";
          link.href = buy ? `${d.root}/${e.slug}` : d.freeHref;
          link.replaceChildren();
          const badge = document.createElement("span");
          badge.className = buy ? "live-ic live-buy" : "live-ic live-free";
          if (buy) badge.innerHTML = '<svg viewBox="0 0 88 84" aria-hidden="true"><use href="#tg-star-gold"/></svg>'; else badge.textContent = "FREE";
          const text = document.createElement("span"); text.className = "live-text";
          const top = document.createElement("span"); top.className = "live-top";
          const app = document.createElement("em"); app.textContent = "blackmagicamera";
          const when = document.createElement("time"); when.textContent = ago(e.at);
          top.append(app, when);
          const b = document.createElement("b"); b.textContent = buy ? titles[e.slug] : d.freeTitle;
          // «Дмитро · підписник каналу»: ім'я з Telegram (бот віддає лише ім'я); не ім'я, а одна літера → «Д***». Фрази по черзі.
          const what = buy ? d.buy : (freeLines.length ? freeLines[(n - 1) % freeLines.length] : d.free);
          const who = e.who ? (e.who.length > 1 ? e.who : `${e.who}***`) : "";
          const small = document.createElement("small"); small.textContent = [who, what].filter(Boolean).join(" · ");
          text.append(top, b, small);
          link.append(badge, text);
        };
        const run = (ms) => {   // шкала: тривалість = скільки лишилося показу
          started = performance.now(); left = ms;
          bar.style.transition = "none"; bar.style.transform = `scaleX(${ms / HOLD})`;
          void bar.offsetWidth;
          bar.style.transition = `transform ${ms}ms linear`; bar.style.transform = "scaleX(0)";
          timer = setTimeout(swap, ms);
        };
        const show = () => { if (stopped) return; render(pick()); live.classList.add("on"); run(HOLD); };
        const swap = () => { live.classList.remove("on"); timer = setTimeout(show, GAP); };
        live.addEventListener("mouseenter", () => {   // пауза під курсором: встигнути прочитати
          if (!live.classList.contains("on")) return;
          clearTimeout(timer);
          left = Math.max(800, left - (performance.now() - started));
          bar.style.transition = "none"; bar.style.transform = `scaleX(${left / HOLD})`;
        });
        live.addEventListener("mouseleave", () => { if (live.classList.contains("on") && !stopped) run(left); });
        close.addEventListener("click", () => {
          stopped = true; clearTimeout(timer); live.classList.remove("on");
          try { sessionStorage.setItem("bmc_live_off", "1"); } catch (e) {}
        });
        timer = setTimeout(show, 4000);
      })
      .catch(() => {});
  }

  // «Свіже з каналу»: час і дати місцевою мовою; поки блок у кадрі, раз на хвилину підтягуємо нові пости, реакції й перегляди.
  const win = document.querySelector(".tg-window");
  if (win) {
    const chat = win.querySelector(".tg-chat"), lang = document.documentElement.lang || "en";
    const localize = (root) => {
      root.querySelectorAll(".tg-time").forEach((t) => {
        const dt = new Date(t.getAttribute("datetime"));
        if (!isNaN(dt)) t.textContent = dt.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
      });
      root.querySelectorAll(".tg-day time").forEach((t) => {
        const dt = new Date(t.getAttribute("datetime"));
        if (!isNaN(dt)) t.textContent = dt.toLocaleDateString(lang, { day: "numeric", month: "long" });
      });
    };
    const playIn = (root) => {
      if (!("IntersectionObserver" in window) || calm) return;
      const io = new IntersectionObserver((es) => es.forEach((e) => {
        const v = e.target;
        if (e.isIntersecting) { if (!v.src) v.src = v.dataset.src; v.play().catch(() => {}); } else { v.pause(); }
      }), { threshold: 0.35 });
      root.querySelectorAll("video[data-src]").forEach((v) => io.observe(v));
    };
    localize(chat);
    let sig = "", visible = false, busy = false;
    const refresh = () => {
      if (!visible || busy || document.hidden) return;
      busy = true;
      fetch(win.dataset.feed, { cache: "no-store" }).then((r) => r.json()).then((d) => {
        if (!d.html || d.sig === sig) return;
        const first = !sig; sig = d.sig;
        if (first) return;   // перший запит лише запам'ятовує стан
        const box = document.createElement("div"); box.innerHTML = d.html;
        const known = new Set([...chat.querySelectorAll(".tg-msg")].map((m) => m.dataset.id));
        const fresh = d.ids.some((id) => !known.has(String(id)));
        if (fresh) {   // нові пости: міняємо стрічку, нові випливають
          chat.innerHTML = d.html;
          chat.querySelectorAll(".tg-msg").forEach((m) => { if (!known.has(m.dataset.id)) m.classList.add("tg-new"); });
          localize(chat); playIn(chat);
        } else {       // ті самі пости: оновлюємо лише реакції й перегляди, відео не перезапускаємо
          box.querySelectorAll(".tg-msg").forEach((m) => {
            const cur = chat.querySelector(`.tg-msg[data-id="${m.dataset.id}"]`);
            if (!cur) return;
            ["tg-reacts", "tg-views"].forEach((c) => { const a = cur.querySelector("." + c), b = m.querySelector("." + c); if (a && b && a.innerHTML !== b.innerHTML) a.innerHTML = b.innerHTML; });
          });
        }
        const subs = win.querySelector(".tg-subs"); if (subs && d.subs && !d.members) subs.textContent = d.subs;   // точне число оновлює живий лічильник
      }).catch(() => {}).finally(() => { busy = false; });
    };
    if ("IntersectionObserver" in window) {
      new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) refresh(); }).observe(win);
      setInterval(refresh, 60000);
    }
  }

  // Меню: розділ, що зараз у кадрі (або щойно обраний), обводиться.
  const spyLinks = [...document.querySelectorAll(".top-nav [data-spy]")];
  const spied = spyLinks.map((a) => document.getElementById(a.dataset.spy)).filter(Boolean);
  if (spied.length && "IntersectionObserver" in window) {
    const spyNav = document.querySelector('.top-nav[data-liquid="spy"]');
    let pillGo = null;
    let aim = null, aimT = 0;   // після кліку їде плавний скрол: розділи, які пролітаємо, не перебивають скло
    const mark = (id, force) => {
      if (!force && aim) { if (id !== aim) return; aim = null; }
      spyLinks.forEach((a) => a.toggleAttribute("aria-current", a.dataset.spy === id));
      if (!pillGo && spyNav) pillGo = liquid(spyNav);   // викликається лише з подій, коли liquid уже оголошено
      if (pillGo) pillGo(spyLinks.find((a) => a.dataset.spy === id) || null);
    };
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) mark(e.target.id); }), { rootMargin: "-40% 0px -55% 0px" });
    spied.forEach((sec) => io.observe(sec));
    addEventListener("scroll", () => { if (scrollY < innerHeight * 0.5) mark(""); }, { passive: true });
    spyLinks.forEach((a) => a.addEventListener("click", () => {
      mark(a.dataset.spy, true);
      aim = a.dataset.spy; clearTimeout(aimT); aimT = setTimeout(() => { aim = null; }, 1600);
    }));
  }

  // Таймкод у кадрі hero: рахує від входу на сторінку, як запис у Blackmagic Camera (24 кадри/с).
  const tc = document.querySelector("[data-tc]");
  if (tc) {
    const t0 = performance.now(), pad = (n) => String(n).padStart(2, "0");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let last = "";
    const tick = (now) => {
      const ms = now - t0, s = Math.floor(ms / 1000);
      const v = `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}:${still ? "00" : pad(Math.floor((ms % 1000) * 24 / 1000))}`;
      if (v !== last) { tc.textContent = v; last = v; }
      if (still) setTimeout(() => tick(performance.now()), 1000 - (ms % 1000)); else requestAnimationFrame(tick);
    };
    tick(t0);
  }

  // Кнопки в Telegram: t.me/<bot>?start=web_<src>__<slug>, не довше 64 символів (інакше без slug).
  document.querySelectorAll("a[data-tg]").forEach((a) => {
    const s = a.dataset.slug;
    let p = `web_${src || "site"}__${s}`;
    if (p.length > 64) p = `web_${src || "site"}`.slice(0, 64);
    a.href = `https://t.me/${BOT}?start=${p}`;
    a.addEventListener("click", () => send("tg_click", s));
  });

  // Слайдер: ручка задає ціль, а --pos плавно доганяє її (без ривків); початок на 36%.
  // Поки людина не торкнулась, він тихо «подихає» вправо раз на ~2 с. Після першого дотику подих вимикається.
  const calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  let slid = false;
  document.querySelectorAll("[data-ba]").forEach((ba) => {
    const range = ba.querySelector(".ba-range"), BASE = 36, NUDGE = 5;
    let cur = BASE, target = BASE, ease = 0.2, raf = 0, touched = false, timer = 0, shown = false;
    const paint = () => {
      cur += (target - cur) * ease;
      if (Math.abs(target - cur) < 0.04) cur = target;
      ba.style.setProperty("--pos", cur.toFixed(2) + "%");
      raf = cur === target ? 0 : requestAnimationFrame(paint);
    };
    const go = (v, e) => { target = v; ease = e; if (!raf) raf = requestAnimationFrame(paint); };
    range.value = BASE;
    range.addEventListener("input", () => {
      touched = true; clearTimeout(timer); ba.classList.add("touched");
      go(parseFloat(range.value), 0.28);
      if (!slid) { slid = true; send("slider", slug); }
    });
    const nudge = () => {
      if (touched || !shown) return;
      go(BASE + NUDGE, 0.045);
      timer = setTimeout(() => { if (!touched) go(BASE, 0.05); timer = setTimeout(nudge, 700); }, 750);
    };
    if (!calm && "IntersectionObserver" in window) {
      new IntersectionObserver(([e]) => {
        shown = e.isIntersecting; clearTimeout(timer);
        if (shown && !touched) timer = setTimeout(nudge, 1200);
      }, { threshold: 0.5 }).observe(ba);
    }
  });
  if ("IntersectionObserver" in window) {
    // Прилипла кнопка з'являється, коли основна кнопка поза екраном.
    document.querySelectorAll("[data-sticky]").forEach((bar) => {
      const target = document.querySelector(bar.dataset.watch);
      if (!target) return;
      new IntersectionObserver(([e]) => { bar.hidden = e.isIntersecting || e.boundingClientRect.top > 0; }).observe(target);
    });
  }

  // Меню мови: плавно виростає з кнопки (скло, пункти випливають по черзі) і так само плавно ховається.
  // <details> лишається основою (без JS меню просто відкривається), JS лише тримає його відкритим, поки грає анімація закриття.
  const lang = document.querySelector("details.lang");
  if (lang) {
    const sum = lang.querySelector("summary");
    let hideT = 0;
    lang.classList.add("js-anim");
    lang.querySelectorAll(".lang-menu li").forEach((li, i) => li.style.setProperty("--i", i));   // черга появи пунктів (CSP: лише через CSSOM)
    const show = () => { clearTimeout(hideT); lang.open = true; requestAnimationFrame(() => requestAnimationFrame(() => lang.classList.add("is-open"))); };
    const hide = () => {
      if (!lang.open) return;
      lang.classList.remove("is-open");
      hideT = setTimeout(() => { lang.open = false; }, calm ? 0 : 260);
    };
    sum.addEventListener("click", (e) => { e.preventDefault(); lang.classList.contains("is-open") ? hide() : show(); });
    document.addEventListener("click", (e) => { if (!lang.contains(e.target)) hide(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && lang.open) { hide(); sum.focus(); } });
  }

  // Живий лічильник підписників (бот, раз на хвилину). Біографія: тисячі з точністю до сотні, вниз (як members_short у luts.py);
  // шапка чату: точне число, зміна плавно «набігає».
  const shortMembers = (n, lang) => {
    if (!n || n < 1000) return "";
    const t = Math.floor(n / 100), whole = t % 10 === 0, k = Math.floor(t / 10);
    const num = whole ? String(k) : k + (["en", "ar", "fa"].includes(lang) ? "." : ",") + (t % 10);
    const pl = { uk: ["тисяча", "тисячі", "тисяч"], ru: ["тысяча", "тысячи", "тысяч"] }[lang];
    if (pl) return num + "\u00a0" + (!whole ? pl[1] : k % 10 === 1 && k % 100 !== 11 ? pl[0] : k % 10 >= 2 && k % 10 <= 4 && !(k % 100 >= 12 && k % 100 <= 14) ? pl[1] : pl[2]);
    return num + ({ en: "K", es: "\u00a0mil", fr: "\u00a0k", id: "\u00a0rb", ar: "\u00a0ألف", fa: "\u00a0هزار" }[lang] || "K");
  };
  const bios = [...document.querySelectorAll("[data-live-subs]")], heads = [...document.querySelectorAll(".tg-subs")];
  if (bios.length || heads.length) {
    const num = (t) => parseInt(String(t).replace(/\D/g, ""), 10);
    const fmt = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
    const flash = (node) => { node.classList.remove("bump"); void node.offsetWidth; node.classList.add("bump"); setTimeout(() => node.classList.remove("bump"), 1200); };
    const roll = (node, to) => {
      const from = num(node.textContent);
      if (!from || isNaN(from) || from === to || calm) { node.textContent = fmt(to); return; }
      const t0 = performance.now(), dur = 900;
      node.classList.add("bump");
      const step = (now) => {
        const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
        node.textContent = fmt(Math.round(from + (to - from) * e));
        if (k < 1) requestAnimationFrame(step); else node.classList.remove("bump");
      };
      requestAnimationFrame(step);
    };
    const pull = () => {
      if (document.hidden) return;
      fetch("/luts/channel.json", { cache: "no-store" }).then((r) => r.json()).then((d) => {
        const n = d.members_n || (d.members && num(d.members));
        if (!n) return;
        heads.forEach((node) => roll(node, n));
        bios.forEach((span) => {
          const b = span.querySelector("bdi"), txt = shortMembers(n, span.dataset.lang);
          if (b && txt && b.textContent !== txt) { b.textContent = txt; flash(b); }
        });
      }).catch(() => {});
    };
    pull();
    setInterval(pull, 60000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) pull(); });
  }

  // «Рідке скло»: скляна капсула перетікає між пунктами (меню розділів і мови у футері), як у iOS 26:
  // у русі тягнеться й трохи сплющується, наприкінці ледь перелітає і пружно стає на місце.
  const liquid = (nav) => {
    const pill = nav.querySelector(".lq-pill");
    if (!pill) return null;
    let cur = null, anim = null;
    const box = (a) => ({ x: a.offsetLeft, w: a.offsetWidth });
    const frame = (x, w, sy = 1) => ({ transform: `translateX(${x}px) scaleY(${sy})`, width: `${w}px` });
    const here = () => {   // де скло зараз насправді (навіть посеред анімації), щоб перерваний рух продовжувався звідти ж
      const n = nav.getBoundingClientRect(), r = pill.getBoundingClientRect();
      return { x: r.left - n.left - nav.clientLeft, w: r.width };
    };
    const go = (a) => {
      if (a === cur) return;
      const from = cur && (anim && anim.playState === "running" ? here() : box(cur)), to = a && box(a);
      cur = a;
      if (anim) anim.cancel();
      if (!to) { pill.classList.remove("on"); return; }
      Object.assign(pill.style, frame(to.x, to.w));
      if (!from || calm || !pill.classList.contains("on")) { pill.classList.add("on"); return; }
      const dist = to.x - from.x, dir = Math.sign(dist), span = Math.abs(dist);
      const l = Math.min(from.x, to.x) + span * 0.18, r = Math.max(from.x + from.w, to.x + to.w) - span * 0.18;
      anim = pill.animate([
        frame(from.x, from.w),
        { ...frame(l, r - l, 0.84), offset: 0.42 },
        { ...frame(to.x + dir * 5, to.w - 2, 1.04), offset: 0.78 },
        frame(to.x, to.w),
      ], { duration: 560 + Math.min(span, 240) * 0.6, easing: "cubic-bezier(.3, .7, .25, 1)" });
      pill.classList.add("moving");
      anim.onfinish = anim.oncancel = () => pill.classList.remove("moving");
    };
    addEventListener("resize", () => { if (cur) Object.assign(pill.style, frame(box(cur).x, box(cur).w)); }, { passive: true });
    return go;
  };
  // Мови у футері: скло пливе за курсором на пружині (rAF), тож швидкий рух по мовах не смикає анімацію, а плавно її доганяє;
  // чим швидше рух, тим довша й тонша крапля. Курсор пішов — за мить скло повертається на поточну мову.
  const springPill = (nav) => {
    const pill = nav.querySelector(".lq-pill"), home = nav.querySelector("[aria-current]");
    if (!pill || !home) return;
    const box = (a) => ({ x: a.offsetLeft, w: a.offsetWidth });
    let t = box(home), x = t.x, w = t.w, vx = 0, vw = 0, raf = 0, last = 0, back = 0;
    const K = 210, C = 2 * Math.sqrt(K) * 0.78;   // жорсткість і трохи недодемпфована пружина: ледь помітний переліт
    const paint = () => {
      const stretch = Math.min(Math.abs(vx) * 0.045, 22), sy = 1 - Math.min(Math.abs(vx) / 3200, 0.16);
      pill.style.width = `${w + stretch}px`;
      pill.style.transform = `translateX(${x - (vx > 0 ? stretch * 0.6 : stretch * 0.4)}px) scaleY(${sy})`;
    };
    const tick = (now) => {
      const dt = Math.min((now - last) / 1000, 1 / 30); last = now;
      vx += (K * (t.x - x) - C * vx) * dt; x += vx * dt;
      vw += (K * (t.w - w) - C * vw) * dt; w += vw * dt;
      paint();
      if (Math.abs(t.x - x) + Math.abs(t.w - w) + Math.abs(vx) / 60 + Math.abs(vw) / 60 > 0.05) raf = requestAnimationFrame(tick);
      else { x = t.x; w = t.w; vx = vw = 0; paint(); raf = 0; pill.classList.remove("moving"); }
    };
    const go = (a) => {
      clearTimeout(back);
      t = box(a);
      if (calm) { x = t.x; w = t.w; paint(); return; }
      if (!raf) { last = performance.now(); raf = requestAnimationFrame(tick); pill.classList.add("moving"); }
    };
    paint(); pill.classList.add("on");
    nav.querySelectorAll("a").forEach((a) => { a.addEventListener("pointerenter", () => go(a)); a.addEventListener("focus", () => go(a)); });
    nav.addEventListener("pointerleave", () => { back = setTimeout(() => go(home), 220); });
    addEventListener("resize", () => { t = box(home); x = t.x; w = t.w; paint(); }, { passive: true });
  };
  document.querySelectorAll('[data-liquid="hover"]').forEach(springPill);

  // Записи екрана на картках і в плитках: грають лише частину з увімкненим LUT (data-start), без «LUT OFF».
  document.querySelectorAll("video[data-start]").forEach((v) => {
    const from = parseFloat(v.dataset.start) || 0;
    v.removeAttribute("loop");
    v.addEventListener("loadedmetadata", () => { v.currentTime = from; });
    v.addEventListener("ended", () => { v.currentTime = from; v.play().catch(() => {}); });
  });

  // Портфоліо: відео вантажиться й грає лише коли в кадрі; без руху при prefers-reduced-motion.
  const still = calm;
  if ("IntersectionObserver" in window && !still) {
    const vids = new IntersectionObserver((es) => es.forEach((e) => {
      const v = e.target;
      if (e.isIntersecting) { if (!v.src) v.src = v.dataset.src; v.play().catch(() => {}); } else { v.pause(); }
    }), { threshold: 0.35 });
    document.querySelectorAll("video[data-src]").forEach((v) => vids.observe(v));
  }

  // Слайдер на відео: «до» (плоска версія) і «після» грають разом; «після» веде, «до» доганяє, якщо розійшлись.
  document.querySelectorAll("[data-vba]").forEach((ba) => {
    const after = ba.querySelector("video.ba-after"), before = ba.querySelector("video.ba-before");
    setInterval(() => {
      if (after.paused || before.readyState < 2) return;
      if (Math.abs(before.currentTime - after.currentTime) > 0.12) before.currentTime = after.currentTime;
      if (before.paused) before.play().catch(() => {});
    }, 250);
  });

  // Стрілки стрічки портфоліо (на телефоні стрічка гортається пальцем).
  document.querySelectorAll("[data-rail-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rail = btn.parentElement.querySelector("[data-rail]");
      const rtl = getComputedStyle(rail).direction === "rtl";
      rail.scrollBy({ left: Number(btn.dataset.railBtn) * rail.clientWidth * 0.8 * (rtl ? -1 : 1), behavior: "smooth" });
    });
  });

  // Вбудований браузер TikTok/Instagram/Facebook: Telegram там відкривається гірше.
  if (/musical_ly|TikTok|Bytedance|Instagram|FBAN|FBAV/i.test(navigator.userAgent)) {
    const bar = document.getElementById("inapp"); if (bar) bar.hidden = false;
  }
})();
