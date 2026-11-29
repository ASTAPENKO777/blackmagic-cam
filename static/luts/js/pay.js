/* /luts: оплата як у боті. Картка (Creem) і крипта (@CryptoBot / USDT на адресу) через API бота /shop/api/*
   на тому ж домені; зірки — звичайне посилання в бот (s.js). Сторінка замовлення /luts/order/<token> малюється тут. */
(() => {
  const el = document.currentScript, LANG = el.dataset.lang || "en", ORDER = el.dataset.order;
  let T = {};
  try { T = JSON.parse(document.getElementById("pay-t").textContent); } catch (e) {}
  const tr = (k, vars) => { let s = T[k] || k; if (vars) for (const v in vars) s = s.replace("{" + v + "}", vars[v]); return s; };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const usd = (c) => "$" + (c / 100).toFixed(2).replace(/\.00$/, "");
  const src = (document.cookie.match(/(?:^|; )bmc_src=([^;]*)/) || [])[1] || "site";
  const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}), cache: "no-store" })
    .then((r) => r.json().catch(() => ({})).then((j) => ({ ok: r.ok, j })));
  const remember = (token) => {
    try {
      const list = JSON.parse(localStorage.getItem("bmc_orders") || "[]").filter((t) => t !== token);
      list.unshift(token); localStorage.setItem("bmc_orders", JSON.stringify(list.slice(0, 10)));
    } catch (e) {}
  };

  const busy = (btn, on) => {
    if (on) { btn.dataset.label = btn.innerHTML; btn.setAttribute("aria-busy", "true"); btn.disabled = true; btn.innerHTML = '<span class="spin" aria-hidden="true"></span>' + esc(btn.textContent); }
    else { btn.removeAttribute("aria-busy"); btn.disabled = false; if (btn.dataset.label) btn.innerHTML = btn.dataset.label; }
  };
  const fail = (btn, code, fallback) => {
    busy(btn, false);
    const box = (btn.closest("[data-pay]") || document).querySelector("[data-pay-err]");
    const msg = tr(code === "off" ? "off" : code === "rate" ? "rate" : fallback);
    if (box) box.textContent = msg; else alert(msg);
  };

  // Картка: одне замовлення + checkout Creem → сторінка оплати. Після оплати Creem відкриває Telegram з LUTs.
  document.querySelectorAll("[data-pay-card]").forEach((btn) => btn.addEventListener("click", () => {
    if (btn.getAttribute("aria-busy") === "true") return;
    busy(btn, true);
    post("/shop/api/card", { slug: btn.dataset.slug, src, lang: LANG }).then(({ ok, j }) => {
      if (!ok || !j.url) return fail(btn, j.error, "cardErr");
      if (j.token) remember(j.token);
      location.assign(j.url);
    }).catch(() => fail(btn, "", "cardErr"));
  }));

  // Крипта: замовлення (рахунок @CryptoBot) → сторінка замовлення на сайті.
  document.querySelectorAll("[data-pay-crypto]").forEach((btn) => btn.addEventListener("click", () => {
    if (btn.getAttribute("aria-busy") === "true") return;
    busy(btn, true);
    post("/shop/api/order", { slug: btn.dataset.slug, src, lang: LANG }).then(({ ok, j }) => {
      if (!ok || !j.token) return fail(btn, j.error, "err");
      remember(j.token);
      location.assign(ORDER + j.token);
    }).catch(() => fail(btn, "", "err"));
  }));
  // Повернення кнопкою «Назад» зі сторінки оплати: кнопки знову активні.
  addEventListener("pageshow", (e) => { if (e.persisted) document.querySelectorAll("[data-pay] [aria-busy]").forEach((b) => busy(b, false)); });

  const page = document.querySelector("[data-order-page]");
  if (!page) return;
  const token = page.dataset.token, stateBox = page.querySelector("[data-o-state]");
  let shown = null, timer = 0;

  const copyRow = (label, value, warn, big) =>
    `<button type="button" class="copy${warn ? " warn" : ""}" data-copy="${esc(value)}"><span class="k">${esc(label)}<b data-done>${esc(tr("copy"))}</b></span>` +
    `<span class="v${big ? " big" : ""}" dir="ltr">${esc(value)}</span></button>`;

  const showPay = (v) => {
    page.querySelectorAll("[data-net]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.net === v.net ? "true" : "false"));
    const box = page.querySelector("[data-o-pay]");
    if (!box) return;
    box.innerHTML = copyRow(tr("amount") + " · USDT", v.amount, false, true) +
      `<p class="muted small">${esc(tr("network"))}: <strong>${esc(v.label)}${v.chain !== v.label ? " (" + esc(v.chain) + ")" : ""}</strong></p>` +
      copyRow(tr("address"), v.address) + (v.memo ? copyRow(tr("memo"), v.memo, true) + `<p class="muted small">${esc(tr("memoNote"))}</p>` : "") +
      `<p class="muted small">${esc(tr("exact"))}</p><span class="sr-only" aria-live="polite" data-copied></span>`;
    box.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", () => {
      const val = b.dataset.copy, done = b.querySelector("[data-done]");
      const ok = () => {
        done.textContent = tr("copied"); box.querySelector("[data-copied]").textContent = tr("copied");
        setTimeout(() => { done.textContent = tr("copy"); }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(val).then(ok, ok); else ok();
    }));
  };

  const pickNet = (net) => {
    const box = page.querySelector("[data-o-pay]");
    box.setAttribute("aria-busy", "true");
    post(`/shop/api/order/${token}/direct`, { net }).then(({ ok, j }) => {
      box.removeAttribute("aria-busy");
      if (ok && j.address) showPay(j); else box.innerHTML = `<p class="muted small">${esc(tr("netErr"))}</p>`;
    }).catch(() => { box.removeAttribute("aria-busy"); box.innerHTML = `<p class="muted small">${esc(tr("netErr"))}</p>`; });
  };

  const draw = (o) => {
    clearInterval(timer);
    page.removeAttribute("aria-busy");
    if (o.status === "missing") {
      page.querySelector("[data-o-title]").textContent = tr("notFound");
      stateBox.innerHTML = "";
      return;
    }
    page.querySelector("[data-o-title]").textContent = o.title || "LUTs";
    page.querySelector("[data-o-price]").textContent = usd(o.cents);
    document.title = (o.title || "LUTs") + " · " + usd(o.cents);
    let s = "";
    if (o.status === "pending") {
      s = `<h2 class="h2-sm"><span class="dot live" aria-hidden="true"></span>${esc(tr("waiting"))}</h2>` +
        (o.pay_url ? `<a class="btn btn-primary" href="${esc(o.pay_url)}" target="_blank" rel="noopener">${esc(tr("payBtn"))}</a>` +
          `<p class="muted small">${esc(tr("waitingNote"))}</p>` : "") +
        (o.direct && o.direct.length ? (o.pay_url ? `<p class="order-or">${esc(tr("orUsdt"))}</p>` : "") +
          `<div class="nets" role="group" aria-label="${esc(tr("network"))}">` +
          o.direct.map((n) => `<button type="button" class="btn" data-net="${esc(n.net)}" aria-pressed="false">${esc(n.label)}</button>`).join("") +
          `</div><div class="order-pay" data-o-pay></div>` : "") +
        `<p class="muted small" data-o-left></p>`;
    } else if (o.status === "paid") {
      s = `<h2 class="h2-sm"><span class="dot ok" aria-hidden="true"></span>${esc(tr("paid"))}</h2>` +
        `<a class="btn btn-primary" href="${esc(o.claim_url)}">${esc(tr("getBtn"))}</a><p class="muted small">${esc(tr("getNote"))}</p>`;
    } else if (o.status === "claimed") {
      s = `<h2 class="h2-sm"><span class="dot ok" aria-hidden="true"></span>${esc(tr("claimed"))}</h2>` +
        `<a class="btn" href="${esc(o.bot_url)}">${esc(tr("openBot"))}</a><p class="muted small">${esc(tr("claimedNote"))}</p>`;
    } else {
      s = `<h2 class="h2-sm"><span class="dot off" aria-hidden="true"></span>${esc(tr("expired"))}</h2><p class="muted small">${esc(tr("expiredNote"))}</p>`;
    }
    stateBox.innerHTML = s;
    page.querySelectorAll("[data-net]").forEach((b) => b.addEventListener("click", () => pickNet(b.dataset.net)));
    if (o.status === "pending" && o.chosen) showPay(o.chosen);
    const left = page.querySelector("[data-o-left]");
    if (left) {
      const upd = () => {
        const sec = Math.max(0, o.expires_at - Math.floor(Date.now() / 1000));
        left.textContent = tr("left", { t: Math.floor(sec / 60) + ":" + ("0" + (sec % 60)).slice(-2) });
      };
      upd(); timer = setInterval(upd, 1000);
    }
  };

  const tick = () => {
    fetch(`/shop/api/order/${token}`, { cache: "no-store" })
      .then((r) => (r.status === 404 ? { status: "missing" } : r.json()))
      .then((o) => {
        if (o.status !== shown) { shown = o.status; draw(o); }
        if (o.status === "pending") setTimeout(tick, document.hidden ? 8000 : 4000);
      })
      .catch(() => setTimeout(tick, 6000));
  };
  remember(token);
  tick();
})();
