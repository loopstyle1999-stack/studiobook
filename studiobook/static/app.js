// Small enhancements. Every page keeps working without JavaScript, except the pop-up forms in the admin area.
document.addEventListener("submit", function (event) {
  var message = event.target.getAttribute("data-confirm");
  if (message && !window.confirm(message)) { event.preventDefault(); }
});

// One tap, one booking: a slow phone connection invites a second tap, and the
// second POST would either double-book or bounce off the unique index.
// The button is not disabled on purpose — its name/value is part of the payload.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (event.defaultPrevented) { return; }
  if (form.dataset.busy) { event.preventDefault(); return; }
  form.dataset.busy = "1";
  form.classList.add("is-busy");
  setTimeout(function () { form.dataset.busy = ""; form.classList.remove("is-busy"); }, 2000);
});

document.querySelectorAll("[data-toggle]").forEach(function (box) {
  var target = document.getElementById(box.getAttribute("data-toggle"));
  function sync() { if (target) { target.hidden = !box.checked; } }
  box.addEventListener("change", sync); sync();
});

// Pop-up forms: <button data-open="id"> opens <dialog id="id">; clicking the backdrop or [data-close] closes it.
document.addEventListener("click", function (event) {
  var opener = event.target.closest("[data-open]");
  if (opener) {
    var dialog = document.getElementById(opener.getAttribute("data-open"));
    if (dialog && dialog.showModal) { dialog.showModal(); }
    return;
  }
  if (event.target.closest("[data-close]")) { var d = event.target.closest("dialog"); if (d) { d.close(); } return; }
  if (event.target.closest("[data-print]")) { window.print(); return; }
  var copier = event.target.closest("[data-copy]");
  if (copier) { copyText(copier); return; }
  if (event.target.tagName === "DIALOG") { event.target.close(); }
});

// Copy a value next to a button (the LAN address), with a fallback for browsers
// that refuse the clipboard API outside a secure context.
function copyText(button) {
  var text = button.getAttribute("data-copy");
  var old = button.textContent;
  var done = function () {
    button.textContent = "✓";
    setTimeout(function () { button.textContent = old; }, 1200);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done, function () {});
    return;
  }
  var area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  try { document.execCommand("copy"); done(); } catch (e) {}
  area.remove();
}

// Remember the last e-mail typed on a sign-in or sign-up form: same laptop,
// same owner, and typing it on a phone keyboard every morning is a chore.
(function () {
  var form = document.querySelector(".login form");
  if (!form) { return; }
  var email = form.querySelector('input[name="email"]');
  if (!email) { return; }
  try {
    var saved = localStorage.getItem("last_email");
    if (saved && !email.value) { email.value = saved; }
  } catch (e) {}
  form.addEventListener("submit", function () {
    try { if (email.value) { localStorage.setItem("last_email", email.value); } } catch (e) {}
  });
})();

// Class form: picking a class type fills in its usual length and capacity.
document.querySelectorAll("select[data-type-select]").forEach(function (select) {
  select.addEventListener("change", function () {
    var option = select.options[select.selectedIndex];
    var form = select.form;
    if (!option.value) { return; }
    form.elements.duration.value = option.getAttribute("data-duration") || form.elements.duration.value;
    form.elements.capacity.value = option.getAttribute("data-capacity") || form.elements.capacity.value;
    if (!form.elements.title.value) { form.elements.title.placeholder = option.text; }
  });
});

// Week calendar: click an empty spot to start a new class at that time.
document.querySelectorAll(".tg-col").forEach(function (column) {
  column.addEventListener("click", function (event) {
    if (event.target !== column) { return; }
    var dialog = document.getElementById("dlg-class");
    if (!dialog) { return; }
    var minutes = Math.round(event.offsetY / 15) * 15 + parseInt(column.getAttribute("data-lo"), 10) * 60;
    var hh = ("0" + Math.floor(minutes / 60)).slice(-2), mm = ("0" + (minutes % 60)).slice(-2);
    var field = dialog.querySelector("input[name=starts_at]");
    if (field) { field.value = column.getAttribute("data-date") + "T" + hh + ":" + mm; }
    dialog.showModal();
  });
});

// Installable app: lets phones offer "Add to Home screen" for the member pages.
if ("serviceWorker" in navigator && /^\/(me|offline)/.test(location.pathname)) {
  navigator.serviceWorker.register("/sw.js").catch(function () {});
}

// ---------------------------------------------------------------- 日期条横向滚动
// 滚轮、拖动、触控板都能用；打开时把选中的那天滚到中间
(function () {
  var strip = document.getElementById("strip");
  if (!strip) { return; }

  // 滚轮：竖向滚动转成横向
  strip.addEventListener("wheel", function (e) {
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      strip.scrollLeft += e.deltaY;
      e.preventDefault();
    }
  }, { passive: false });

  // 鼠标拖动
  var down = false, startX = 0, startLeft = 0, moved = false;
  strip.addEventListener("mousedown", function (e) {
    down = true; moved = false; startX = e.pageX; startLeft = strip.scrollLeft;
    strip.classList.add("dragging");
  });
  window.addEventListener("mouseup", function () {
    down = false; strip.classList.remove("dragging");
  });
  strip.addEventListener("mousemove", function (e) {
    if (!down) { return; }
    var dx = e.pageX - startX;
    if (Math.abs(dx) > 4) { moved = true; }
    strip.scrollLeft = startLeft - dx;
    if (moved) { e.preventDefault(); }
  });
  // 拖动结束时不要触发链接点击
  strip.addEventListener("click", function (e) {
    if (moved) { e.preventDefault(); e.stopPropagation(); moved = false; }
  }, true);

  // 打开时让选中的那天出现在视野中间
  var on = strip.querySelector(".day.on");
  if (on) {
    var target = on.offsetLeft - strip.clientWidth / 2 + on.offsetWidth / 2;
    strip.scrollTo({ left: Math.max(0, target), behavior: "instant" in strip ? "instant" : "auto" });
  }
})();

// ---------------------------------------------------------------- 月历收起状态
// 记住上次是展开还是收起，下次打开还是那样
(function () {
  var box = document.getElementById("cal");
  if (!box) { return; }
  try {
    if (localStorage.getItem("calOpen") === "0") { box.removeAttribute("open"); }
    box.addEventListener("toggle", function () {
      localStorage.setItem("calOpen", box.open ? "1" : "0");
    });
  } catch (e) { /* 隐私模式下 localStorage 不可用，忽略 */ }
})();

// ---------------------------------------------------------------------------
// Motion: reveal on scroll, stagger, counting numbers.
// Everything here is progressive — without JS or with reduced motion the page
// is simply static and complete.
// ---------------------------------------------------------------------------
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || !("IntersectionObserver" in window)) { return; }

  var groups = document.querySelectorAll(".content, .narrow");
  var targets = [];
  groups.forEach(function (root) {
    root.querySelectorAll(".pagehead, .card, .cls, .cls2, .slot, .planbox, .codecard, .list > *").forEach(function (el) {
      if (el.closest("dialog")) { return; }
      el.classList.add("reveal");
      var siblings = Array.prototype.filter.call(el.parentNode.children, function (n) { return n.classList.contains("reveal"); });
      var i = siblings.indexOf(el);
      if (i > 0) { el.style.setProperty("--d", Math.min(i * 45, 270) + "ms"); }
      targets.push(el);
    });
  });

  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) { return; }
      entry.target.classList.add("in");
      count(entry.target);
      io.unobserve(entry.target);
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.05 });

  targets.forEach(function (el) { io.observe(el); });

  // numbers in KPI cards tick up once, keeping prefix, suffix and separators
  function count(el) {
    var num = el.classList.contains("kpi") ? el.querySelector(".n") : el.querySelector(".kpi .n");
    if (!num || num.dataset.counted) { return; }
    var m = /^([^\d]*)([\d.,]+)(.*)$/.exec(num.textContent.trim());
    if (!m) { return; }
    num.dataset.counted = "1";
    var prefix = m[1], raw = m[2], suffix = m[3];
    var comma = raw.indexOf(",") !== -1;
    var decimals = (raw.split(".")[1] || "").length;
    var target = parseFloat(raw.replace(/,/g, ""));
    if (!isFinite(target) || target === 0) { return; }
    var start = performance.now(), dur = 900;
    function frame(now) {
      var t = Math.min((now - start) / dur, 1);
      var eased = 1 - Math.pow(1 - t, 3);
      var value = target * eased;
      var text = decimals ? value.toFixed(decimals) : Math.round(value).toString();
      if (comma) { text = Number(text).toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }); }
      num.textContent = prefix + text + suffix;
      if (t < 1) { requestAnimationFrame(frame); }
      else { num.textContent = prefix + raw + suffix; }
    }
    requestAnimationFrame(frame);
  }
})();

// ---------------------------------------------------------------------------
// Interaction: toasts, in-place schedule navigation, async booking, progress.
// All of it is progressive — every form and link still works with a full load.
// ---------------------------------------------------------------------------
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- toasts -------------------------------------------------------------
  var host = null;
  function toastHost() {
    if (!host) {
      host = document.createElement("div");
      host.className = "toasts";
      host.setAttribute("aria-live", "polite");
      document.body.appendChild(host);
    }
    return host;
  }
  function toast(message, kind) {
    if (!message) { return; }
    var box = document.createElement("div");
    box.className = "toast " + (kind || "ok");
    var text = document.createElement("span");
    text.textContent = message;
    var x = document.createElement("button");
    x.type = "button";
    x.className = "toast-x";
    x.setAttribute("aria-label", "close");
    x.innerHTML = "&times;";
    box.appendChild(text);
    box.appendChild(x);
    var box_host = toastHost();
    box_host.appendChild(box);
    while (box_host.children.length > 3) { box_host.removeChild(box_host.firstChild); }
    var timer = setTimeout(close, 3800);
    function close() {
      clearTimeout(timer);
      box.classList.add("out");
      setTimeout(function () { if (box.parentNode) { box.parentNode.removeChild(box); } }, 280);
    }
    box.addEventListener("click", close);
    return box;
  }
  window.sbToast = toast;

  // ---- swap the server-rendered region into the page ----------------------
  function swapRegion(doc) {
    var fresh = doc.querySelector("[data-swap]");
    var current = document.querySelector("[data-swap]");
    if (!fresh || !current) { return false; }
    var replace = function () { current.parentNode.replaceChild(fresh, current); };
    if (document.startViewTransition && !reduce) {
      // morph the region in place; the named parts of the page animate, the rest stays put
      document.startViewTransition(replace);
    } else {
      fresh.classList.add("swap-in");
      replace();
    }
    var newChip = doc.querySelector(".credit-chip");
    var oldChip = document.querySelector(".credit-chip");
    if (newChip && oldChip) {
      // copy the markup, not just textContent — the number and the word are separate parts now
      oldChip.replaceChildren.apply(oldChip,
        Array.prototype.map.call(newChip.childNodes, function (n) { return n.cloneNode(true); }));
      oldChip.className = newChip.className;
      oldChip.setAttribute("data-credits", newChip.getAttribute("data-credits") || "");
      oldChip.classList.remove("bump");
      void oldChip.offsetWidth;
      oldChip.classList.add("bump");
    }
    return true;
  }

  // a credit chip flies from the button into the counter
  function flyChip(fromRect, text) {
    if (reduce || !fromRect || !text) { return; }
    var chip = document.querySelector(".credit-chip");
    if (!chip) { return; }
    var to = chip.getBoundingClientRect();
    var size = 34;
    var left = fromRect.left + fromRect.width / 2 - size / 2;
    var top = fromRect.top + fromRect.height / 2 - size / 2;
    var el = document.createElement("div");
    el.className = "fly-chip";
    el.textContent = text;
    el.style.left = left + "px";
    el.style.top = top + "px";
    el.style.width = size + "px";
    el.style.height = size + "px";
    document.body.appendChild(el);
    var dx = (to.left + to.width / 2) - (left + size / 2);
    var dy = (to.top + to.height / 2) - (top + size / 2);
    var anim = el.animate([
      { transform: "translate(0,0) scale(1)", opacity: 1 },
      { transform: "translate(" + dx * 0.55 + "px," + (dy * 0.55 - 60) + "px) scale(.72)", opacity: 1, offset: .55 },
      { transform: "translate(" + dx + "px," + dy + "px) scale(.12)", opacity: 0 }
    ], { duration: 760, easing: "cubic-bezier(.22,1,.36,1)" });
    anim.onfinish = function () { el.remove(); };
  }

  function samePage(url) {
    return url.pathname === location.pathname;
  }

  function load(url, push) {
    var region = document.querySelector("[data-swap]");
    if (!region) { location.href = url; return; }
    region.classList.add("is-loading");
    fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (res) {
        if (!res.ok) { throw new Error("http " + res.status); }
        return res.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        if (!swapRegion(doc)) { throw new Error("no region"); }
        if (push) { history.pushState({ swap: true }, "", url); }
      })
      .catch(function () { location.href = url; });
  }

  // day / class-type links inside the member schedule never reload the page
  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) { return; }
    var link = event.target.closest("a");
    if (!link || link.target || link.hasAttribute("download")) { return; }
    var url;
    try { url = new URL(link.href, location.href); } catch (err) { return; }
    if (url.origin !== location.origin || !samePage(url)) { return; }
    if (!/[?&](day|type)=/.test(url.search)) { return; }
    event.preventDefault();
    load(url.href, true);
  });

  window.addEventListener("popstate", function () {
    if (document.querySelector("[data-swap]")) { load(location.href, false); }
  });

  // ---- forms that post in the background ---------------------------------
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.hasAttribute("data-async") || event.defaultPrevented) { return; }
    event.preventDefault();

    var submitter = event.submitter || form.querySelector('button[type="submit"], button:not([type])');
    var data;
    try { data = submitter ? new FormData(form, submitter) : new FormData(form); }
    catch (err) { data = new FormData(form); }
    if (submitter && submitter.name && !data.has(submitter.name)) {
      data.append(submitter.name, submitter.value || "");
    }

    var fromRect = submitter ? submitter.getBoundingClientRect() : null;
    var action = form.getAttribute("action") || "";
    var flyText = submitter && submitter.value === "waitlist" ? ""
      : (/\/cancel\//.test(action) ? "+1" : (/\/book$/.test(action) ? "\u22121" : ""));

    form.classList.add("busy");
    fetch(form.action, {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" }
    })
      .then(function (res) {
        if (!res.ok) { throw new Error("http " + res.status); }
        return res.text().then(function (html) { return { html: html, url: res.url }; });
      })
      .then(function (result) {
        var final = new URL(result.url || form.action, location.href);
        if (!samePage(final) || !document.querySelector("[data-swap]")) { location.assign(final.href); return; }
        var doc = new DOMParser().parseFromString(result.html, "text/html");
        if (!swapRegion(doc)) { location.assign(final.href); return; }
        var flash = doc.querySelector(".flash");
        if (flash) {
          var failed = flash.classList.contains("error");
          toast(flash.textContent.trim(), failed ? "bad" : "ok");
          if (!failed && flyText) { flyChip(fromRect, flyText); }
          if (!failed && window.sbPetSay) {
            window.sbPetSay(flyText === "+1" ? "cancelled" : (flyText ? "booked" : "waitlisted"));
          }
        }
      })
      .catch(function () {
        toast("连接中断，请再试一次", "bad");
      })
      .then(function () { form.classList.remove("busy"); });
  });

  // ---- keyboard: ← → change day, t jumps to today ------------------------
  document.addEventListener("keydown", function (event) {
    if (event.metaKey || event.ctrlKey || event.altKey) { return; }
    if (event.target.closest("input, textarea, select, [contenteditable]")) { return; }
    var navs = document.querySelectorAll(".cal-nav[href]");
    if (event.key === "ArrowLeft" && navs.length) { event.preventDefault(); navs[0].click(); }
    if (event.key === "ArrowRight" && navs.length) { event.preventDefault(); navs[navs.length - 1].click(); }
    if ((event.key === "t" || event.key === "T") && document.querySelector(".cal-foot a")) {
      event.preventDefault();
      document.querySelector(".cal-foot a").click();
    }
  });

  if (reduce) { return; }

  // ---- reading progress --------------------------------------------------
  var bar = document.createElement("div");
  bar.className = "progress";
  document.body.appendChild(bar);
  var pending = false;
  function paint() {
    pending = false;
    var doc = document.documentElement;
    var max = doc.scrollHeight - doc.clientHeight;
    bar.style.transform = "scaleX(" + (max > 40 ? Math.min(1, doc.scrollTop / max) : 0) + ")";
  }
  window.addEventListener("scroll", function () { if (!pending) { pending = true; requestAnimationFrame(paint); } }, { passive: true });
  window.addEventListener("resize", paint);
  paint();

  // ---- spotlight that follows the cursor over cards ----------------------
  if (window.matchMedia && window.matchMedia("(hover: hover)").matches) {
    var frame = 0, last = null;
    document.addEventListener("pointermove", function (event) {
      last = event;
      if (frame) { return; }
      frame = requestAnimationFrame(function () {
        frame = 0;
        var card = last.target.closest(".card, .cls2, .cls");
        if (!card) { return; }
        var box = card.getBoundingClientRect();
        card.style.setProperty("--mx", (last.clientX - box.left) + "px");
        card.style.setProperty("--my", (last.clientY - box.top) + "px");
        card.classList.add("lit");
      });
    }, { passive: true });
    document.addEventListener("pointerout", function (event) {
      var card = event.target.closest(".lit");
      if (card && !card.contains(event.relatedTarget)) { card.classList.remove("lit"); }
    });
  }
})();

// ---------------------------------------------------------------------------
// Command palette (Ctrl/Cmd + K) — built from the sidebar, so it follows i18n.
// ---------------------------------------------------------------------------
(function () {
  var nav = document.querySelector(".side .nav");
  if (!nav) { return; }
  var links = [].slice.call(nav.querySelectorAll("a"));
  if (!links.length) { return; }

  var zh = (document.documentElement.lang || "en").toLowerCase().indexOf("zh") === 0;
  var TEXT = zh
    ? { jump: "跳转到…", hint: "↑↓ 选择 · ↵ 打开 · esc 关闭", none: "没有匹配的页面" }
    : { jump: "Jump to…", hint: "↑↓ to move · ↵ to open · esc to close", none: "Nothing matches" };

  var wrap = document.createElement("div");
  wrap.className = "palette";
  wrap.hidden = true;
  wrap.innerHTML =
    '<div class="palette-box" role="dialog" aria-modal="true">' +
      '<input class="palette-input" type="text" autocomplete="off" spellcheck="false">' +
      '<ul class="palette-list"></ul>' +
      '<div class="palette-foot"><span></span></div>' +
    '</div>';
  document.body.appendChild(wrap);

  var input = wrap.querySelector(".palette-input");
  var list = wrap.querySelector(".palette-list");
  wrap.querySelector(".palette-foot span").textContent = TEXT.hint;
  input.placeholder = TEXT.jump;

  var items = links.map(function (a) {
    var icon = a.querySelector("svg");
    return {
      label: (a.textContent || "").trim(),
      href: a.getAttribute("href"),
      icon: icon ? icon.outerHTML : ""
    };
  });
  var active = 0, shown = [];

  function render(query) {
    var q = (query || "").trim().toLowerCase();
    shown = items.filter(function (it) { return !q || it.label.toLowerCase().indexOf(q) !== -1; });
    active = Math.min(active, Math.max(shown.length - 1, 0));
    list.innerHTML = "";
    if (!shown.length) {
      var empty = document.createElement("div");
      empty.className = "palette-empty";
      empty.textContent = TEXT.none;
      list.appendChild(empty);
      return;
    }
    shown.forEach(function (it, i) {
      var li = document.createElement("li");
      if (i === active) { li.className = "on"; }
      li.innerHTML = it.icon + "<span></span><span class=\"k\">↵</span>";
      li.querySelector("span").textContent = it.label;
      li.addEventListener("mouseenter", function () { setActive(i); });
      li.addEventListener("click", function () { go(it); });
      list.appendChild(li);
    });
  }

  function setActive(i) {
    active = i;
    [].slice.call(list.children).forEach(function (li, n) {
      li.classList.toggle("on", n === i);
      if (n === i) { li.scrollIntoView({ block: "nearest" }); }
    });
  }

  function go(item) {
    close();
    if (item && item.href) { location.href = item.href; }
  }

  function open() {
    wrap.hidden = false;
    input.value = "";
    active = 0;
    render("");
    input.focus();
  }
  function close() { wrap.hidden = true; }

  input.addEventListener("input", function () { active = 0; render(input.value); });
  input.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown") { event.preventDefault(); setActive(Math.min(active + 1, shown.length - 1)); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setActive(Math.max(active - 1, 0)); }
    else if (event.key === "Enter") { event.preventDefault(); go(shown[active]); }
    else if (event.key === "Escape") { event.preventDefault(); close(); }
  });
  wrap.addEventListener("click", function (event) { if (event.target === wrap) { close(); } });

  document.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && (event.key === "k" || event.key === "K")) {
      event.preventDefault();
      if (wrap.hidden) { open(); } else { close(); }
    }
  });

  var foot = document.querySelector(".side .foot");
  if (foot) {
    var hint = document.createElement("button");
    hint.type = "button";
    hint.className = "cmdk";
    hint.textContent = /Mac|iPhone|iPad/.test(navigator.platform || "") ? "⌘K" : "Ctrl K";
    hint.addEventListener("click", open);
    foot.insertBefore(hint, foot.firstChild);
  }
})();

// ---------------------------------------------------------------------------
// Week grid: drag a class to another day or time. Click still opens the class.
// ---------------------------------------------------------------------------
(function () {
  var grid = document.querySelector(".tg");
  if (!grid) { return; }
  var csrfField = document.querySelector('input[name="csrf"]');
  var drag = null, suppressClick = false;

  function minutesAt(col, clientY) {
    var box = col.getBoundingClientRect();
    var lo = parseInt(col.getAttribute("data-lo"), 10) || 0;
    var raw = (clientY - box.top) / 1 + lo * 60;   // one pixel per minute
    return Math.round(raw / 15) * 15;
  }

  function stamp(dateStr, minutes) {
    var hh = ("0" + Math.floor(minutes / 60)).slice(-2);
    var mm = ("0" + (minutes % 60)).slice(-2);
    return dateStr + " " + hh + ":" + mm;
  }

  function begin(event) {
    var ev = drag.el;
    var box = ev.getBoundingClientRect();
    if (drag.mode === "resize") {
      drag.box = box;
      drag.origHeight = parseFloat(ev.style.height || "0");
      drag.newDuration = Math.round(drag.origHeight / 15) * 15;
      ev.classList.add("resizing");
      document.body.classList.add("is-dragging");
      var tip = document.createElement("div");
      tip.className = "resize-tip";
      document.body.appendChild(tip);
      drag.tip = tip;
      drag.started = true;
      return;
    }
    var ghost = ev.cloneNode(true);
    ghost.className = "drag-ghost";
    ghost.style.width = box.width + "px";
    ghost.style.height = box.height + "px";
    ghost.style.left = box.left + "px";
    ghost.style.top = box.top + "px";
    ghost.style.setProperty("--c", ev.style.getPropertyValue("--c") || "");
    document.body.appendChild(ghost);
    ev.classList.add("dragging");
    document.body.classList.add("is-dragging");
    drag.ghost = ghost;
    drag.offsetX = drag.x - box.left;
    drag.offsetY = drag.y - box.top;
    drag.height = box.height;
    drag.started = true;
    var col = ev.closest(".tg-col");
    drag.originDate = col ? col.getAttribute("data-date") : "";
    drag.originMinutes = (col ? parseInt(col.getAttribute("data-lo"), 10) || 0 : 0) * 60 + parseFloat(ev.style.top || "0");
  }

  function resizeTo(event) {
    var height = Math.max(15, Math.round((event.clientY - drag.box.top) / 15) * 15);
    var maxHeight = (drag.box.top - drag.box.top) + drag.el.parentNode.clientHeight - parseFloat(drag.el.style.top || "0");
    height = Math.min(height, Math.max(15, Math.round(maxHeight / 15) * 15));
    drag.newDuration = height;
    drag.el.style.height = height + "px";
    var col = drag.el.closest(".tg-col");
    var lo = col ? parseInt(col.getAttribute("data-lo"), 10) || 0 : 0;
    var startMin = lo * 60 + parseFloat(drag.el.style.top || "0");
    drag.tip.textContent = stamp("", startMin + height).trim() + " · " + height + " min";
    drag.tip.style.left = (drag.box.left + drag.box.width / 2) + "px";
    drag.tip.style.top = (drag.box.top + height + 6) + "px";
  }

  function move(event) {
    if (!drag.started) {
      if (Math.abs(event.clientX - drag.x) < 6 && Math.abs(event.clientY - drag.y) < 6) { return; }
      begin(event);
    }
    if (drag.mode === "resize") { resizeTo(event); return; }
    drag.ghost.style.left = (event.clientX - drag.offsetX) + "px";
    drag.ghost.style.top = (event.clientY - drag.offsetY) + "px";

    var under = document.elementFromPoint(event.clientX, event.clientY);
    var col = under && under.closest ? under.closest(".tg-col") : null;
    if (!col) { return; }

    var minutes = minutesAt(col, event.clientY - drag.offsetY + drag.height / 2);
    var lo = parseInt(col.getAttribute("data-lo"), 10) || 0;
    var maxMinutes = lo * 60 + col.clientHeight - drag.height;
    minutes = Math.max(lo * 60, Math.min(minutes, maxMinutes));

    if (drag.mark && drag.mark.parentNode !== col) { drag.mark.remove(); drag.mark = null; }
    if (!drag.mark) {
      drag.mark = document.createElement("div");
      drag.mark.className = "drop-mark";
      drag.mark.innerHTML = "<span></span>";
    }
    drag.mark.style.top = (minutes - lo * 60) + "px";
    drag.mark.style.height = drag.height + "px";
    drag.mark.querySelector("span").textContent = stamp("", minutes).trim();
    if (drag.mark.parentNode !== col) { col.appendChild(drag.mark); }

    var previous = grid.querySelector(".tg-col.drop-over");
    if (previous && previous !== col) { previous.classList.remove("drop-over"); }
    col.classList.add("drop-over");

    drag.target = { date: col.getAttribute("data-date"), minutes: minutes };
    drag.sameSlot = drag.originDate === col.getAttribute("data-date") && drag.originMinutes === minutes;
  }

  function cleanup() {
    if (!drag) { return; }
    if (drag.ghost) { drag.ghost.remove(); }
    if (drag.mark) { drag.mark.remove(); }
    if (drag.el) { drag.el.classList.remove("dragging"); drag.el.classList.remove("resizing"); }
    if (drag.tip) { drag.tip.remove(); }
    var over = grid.querySelector(".tg-col.drop-over");
    if (over) { over.classList.remove("drop-over"); }
    document.body.classList.remove("is-dragging");
  }

  function refreshGrid() {
    fetch(location.href, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (res) { return res.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var fresh = doc.querySelector(".tg"), old = document.querySelector(".tg");
        if (fresh && old) { old.replaceWith(fresh); }
        var freshAgenda = doc.querySelector(".agenda"), oldAgenda = document.querySelector(".agenda");
        if (freshAgenda && oldAgenda) { oldAgenda.replaceWith(freshAgenda); }
      })
      .catch(function () { location.reload(); });
  }

  function drop() {
    var d = drag;
    cleanup();
    drag = null;
    suppressClick = true;
    setTimeout(function () { suppressClick = false; }, 60);
    if (!d || !d.started) { return; }

    if (d.mode === "resize") {
      if (!d.newDuration || d.newDuration === Math.round(d.origHeight / 15) * 15) {
        d.el.style.height = d.origHeight + "px";
        return;
      }
      var size = new URLSearchParams();
      size.set("csrf", csrfField ? csrfField.value : "");
      size.set("duration_min", d.newDuration);
      fetch("/admin/classes/" + d.id + "/resize", {
        method: "POST", body: size, credentials: "same-origin",
        headers: { "X-Requested-With": "fetch" }
      })
        .then(function (res) { return res.json().then(function (json) { return { ok: res.ok, json: json }; }); })
        .then(function (result) {
          window.sbToast(result.json.message || (result.ok ? "Updated." : "Could not change the length."),
                         result.ok ? "ok" : "bad");
          if (result.ok) { refreshGrid(); } else { d.el.style.height = d.origHeight + "px"; }
        })
        .catch(function () {
          d.el.style.height = d.origHeight + "px";
          window.sbToast("连接中断，请再试一次", "bad");
        });
      return;
    }

    if (!d.target || d.sameSlot) { return; }

    var body = new URLSearchParams();
    body.set("csrf", csrfField ? csrfField.value : "");
    body.set("starts_at", stamp(d.target.date, d.target.minutes));

    fetch("/admin/classes/" + d.id + "/move", {
      method: "POST", body: body, credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" }
    })
      .then(function (res) { return res.json().then(function (json) { return { ok: res.ok, json: json }; }); })
      .then(function (result) {
        window.sbToast(result.json.message || (result.ok ? "Moved." : "Could not move this class."),
                       result.ok ? "ok" : "bad");
        if (result.ok) { refreshGrid(); }
      })
      .catch(function () { window.sbToast("连接中断，请再试一次", "bad"); });
  }

  // links are draggable by default; the browser would start a native drag and
  // swallow every pointermove, so turn it off for the grid
  grid.addEventListener("dragstart", function (event) { event.preventDefault(); });

  grid.addEventListener("pointerdown", function (event) {
    if (event.button !== 0) { return; }
    var ev = event.target.closest(".tg-ev");
    if (!ev) { return; }
    var box = ev.getBoundingClientRect();
    drag = {
      el: ev, x: event.clientX, y: event.clientY, started: false, target: null,
      mode: event.clientY > box.bottom - 10 ? "resize" : "move",
      id: (ev.getAttribute("href") || "").split("/").pop()
    };
  });

  document.addEventListener("pointermove", function (event) {
    if (!drag) { return; }
    if (event.cancelable && drag.started) { event.preventDefault(); }
    move(event);
  }, { passive: false });

  document.addEventListener("pointerup", function () {
    if (!drag) { return; }
    if (drag.started) { drop(); } else { drag = null; }
  });

  document.addEventListener("pointercancel", function () {
    cleanup();
    drag = null;
  });

  // a finished drag must not turn into a click on whatever is under the cursor
  document.addEventListener("click", function (event) {
    if (suppressClick) {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);
})();

// ---------------------------------------------------------------------------
// Live seat counts: the week grid and the front desk poll a tiny JSON payload,
// so a booking that lands on someone's phone shows up without a refresh.
// ---------------------------------------------------------------------------
(function () {
  var grid = document.querySelector(".tg");
  var cards = document.querySelectorAll("[data-class]");
  if (!grid && !cards.length) { return; }

  var week = "";
  var firstCol = document.querySelector(".tg-col[data-date]");
  if (firstCol) { week = firstCol.getAttribute("data-date"); }

  var title = document.querySelector(".pagehead h1");
  var badge = document.createElement("span");
  badge.className = "live";
  badge.innerHTML = "<i></i>LIVE";
  badge.title = "Updates every 15 seconds";
  if (title) { title.appendChild(badge); }

  function flash(el) {
    el.classList.remove("live-flash");
    void el.offsetWidth;
    el.classList.add("live-flash");
    setTimeout(function () { el.classList.remove("live-flash"); }, 1400);
  }

  function apply(data) {
    var g = document.querySelector(".tg");
    Object.keys(data).forEach(function (id) {
      var d = data[id];

      var link = g ? g.querySelector('.tg-ev[href$="/' + id + '"]') : null;
      if (link) {
        var small = link.querySelector("small");
        if (small) {
          var before = small.textContent;
          var head = d.b + "/" + d.c + (d.w ? " +" + d.w : "");
          var after = before.replace(/^\d+\/\d+( \+?\d+)?/, head);
          if (after !== before) { small.textContent = after; flash(small); }
        }
        link.classList.toggle("full", d.left <= 0);
      }

      var card = document.querySelector('[data-class="' + id + '"]');
      if (card) {
        var pill = card.querySelector(".pill");
        if (pill) {
          var want = d.b + " / " + d.c;
          if (pill.textContent.trim() !== want) { pill.textContent = want; flash(pill); }
          pill.classList.toggle("bad", d.left <= 0);
          pill.classList.toggle("brand", d.left > 0);
        }
      }
    });
  }

  var timer = 0;
  function poll() {
    if (document.hidden) { timer = setTimeout(poll, 15000); return; }
    var url = "/admin/live" + (week ? "?week=" + week : "");
    fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (res) { if (!res.ok) { throw new Error("http"); } return res.json(); })
      .then(function (data) {
        if (badge) { badge.classList.remove("off"); }
        apply(data.classes || {});
        timer = setTimeout(poll, 15000);
      })
      .catch(function () {
        if (badge) { badge.classList.add("off"); }
        timer = setTimeout(poll, 30000);
      });
  }

  timer = setTimeout(poll, 1500);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) { clearTimeout(timer); poll(); }
  });
})();

// ---------------------------------------------------------------------------
// Front desk: one box to find anyone booked in today and check them in.
// ---------------------------------------------------------------------------
(function () {
  var desk = document.getElementById("desk");
  var input = document.getElementById("desk-q");
  var list = document.getElementById("desk-results");
  if (!desk || !input || !list) { return; }

  var TEXT = {
    none: desk.getAttribute("data-none") || "Nobody matches",
    done: desk.getAttribute("data-done") || "Checked in",
    act: desk.getAttribute("data-act") || "Present"
  };
  var csrfField = document.querySelector('input[name="csrf"]');
  var shown = [], active = 0;

  function rows() { return [].slice.call(document.querySelectorAll("[data-booking]")); }
  function statusOf(row) { return row.getAttribute("data-status") || "booked"; }

  // "sb-575-a1b2", "SB575A1B2" and "575" should all find the same person
  function flat(value) { return (value || "").toLowerCase().replace(/[\s-]/g, ""); }

  function find(query) {
    var q = query.trim().toLowerCase();
    if (!q) { return []; }
    var flatQuery = flat(q);
    var digits = /^\d+$/.test(q);
    return rows().filter(function (row) {
      // a bare number is a booking id, not a fragment of somebody's name
      if (digits) { return row.getAttribute("data-booking") === q; }
      return flat(row.getAttribute("data-name")).indexOf(flatQuery) !== -1
        || flat(row.getAttribute("data-email")).indexOf(flatQuery) !== -1
        || flat(row.getAttribute("data-code")).indexOf(flatQuery) !== -1;
    });
  }

  function paint() {
    [].slice.call(list.children).forEach(function (li, i) {
      li.classList.toggle("on", i === active);
      if (i === active) { li.scrollIntoView({ block: "nearest" }); }
    });
  }

  function render(query) {
    shown = find(query);
    active = 0;
    list.innerHTML = "";
    if (!query.trim()) { list.hidden = true; return; }
    list.hidden = false;
    if (!shown.length) {
      var empty = document.createElement("div");
      empty.className = "desk-none";
      empty.textContent = TEXT.none;
      list.appendChild(empty);
      return;
    }
    shown.forEach(function (row, i) {
      var done = statusOf(row) === "attended";
      var li = document.createElement("li");
      if (done) { li.className = "done"; }
      li.innerHTML = '<span class="who"><b></b><small></small></span><span class="go"></span>';
      li.querySelector("b").textContent = row.getAttribute("data-name") || "";
      li.querySelector("small").textContent =
        (row.getAttribute("data-label") || "") + " · " + (row.getAttribute("data-email") || "");
      li.querySelector(".go").textContent = done ? TEXT.done : TEXT.act;
      li.addEventListener("mouseenter", function () { active = i; paint(); });
      li.addEventListener("click", function () { act(row); });
      list.appendChild(li);
    });
    paint();
  }

  function refreshCard(classId) {
    return fetch(location.href, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (res) { return res.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var fresh = doc.querySelector('[data-class="' + classId + '"]');
        var old = document.querySelector('[data-class="' + classId + '"]');
        if (fresh && old) { old.replaceWith(fresh); }
      })
      .catch(function () { location.reload(); });
  }

  function act(row) {
    var id = row.getAttribute("data-booking");
    var classId = row.getAttribute("data-class");
    var next = statusOf(row) === "attended" ? "booked" : "attended";
    var body = new FormData();
    body.set("csrf", csrfField ? csrfField.value : "");
    body.set("status", next);
    row.classList.add("busy");
    fetch("/admin/bookings/" + id + "/mark", {
      method: "POST", body: body, credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" }
    })
      .then(function (res) { return res.json().then(function (json) { return { ok: res.ok, json: json }; }); })
      .then(function (result) {
        window.sbToast(result.json.message || TEXT.done, result.ok ? "ok" : "bad");
        if (!result.ok) { row.classList.remove("busy"); return; }
        return refreshCard(classId).then(function () {
          if (input.value.trim()) { render(input.value); }
        });
      })
      .catch(function () {
        row.classList.remove("busy");
        window.sbToast("连接中断，请再试一次", "bad");
      });
  }

  input.addEventListener("input", function () { render(input.value); });
  input.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown") { event.preventDefault(); active = Math.min(active + 1, shown.length - 1); paint(); }
    else if (event.key === "ArrowUp") { event.preventDefault(); active = Math.max(active - 1, 0); paint(); }
    else if (event.key === "Enter") {
      event.preventDefault();
      if (shown[active]) { act(shown[active]); }
    } else if (event.key === "Escape") {
      input.value = "";
      render("");
      input.blur();
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) { return; }
    if (event.target.closest("input, textarea, select, [contenteditable]")) { return; }
    event.preventDefault();
    input.focus();
    input.select();
  });
})();

// ---------------------------------------------------------------------------
// Reports: export daily revenue sparkline as a crisp Paper & Ink PNG
// ---------------------------------------------------------------------------
(function () {
  var btn = document.getElementById("export-chart-png");
  var spark = document.getElementById("revenue-spark");
  if (!btn || !spark) { return; }
  btn.addEventListener("click", function () {
    var bars = [].slice.call(spark.querySelectorAll("i"));
    if (!bars.length) { return; }
    var w = 880, h = 340, padL = 44, padR = 28, padT = 64, padB = 46;
    var canvas = document.createElement("canvas");
    canvas.width = w * 2; canvas.height = h * 2;
    var ctx = canvas.getContext("2d");
    ctx.scale(2, 2);
    ctx.fillStyle = "#fcfaf4";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#d6cdba";
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1);

    var month = btn.getAttribute("data-month") || "";
    var title = btn.getAttribute("data-title") || "Daily revenue";
    ctx.fillStyle = "#16130e";
    ctx.font = "600 18px Georgia, serif";
    ctx.fillText(title + (month ? " · " + month : ""), padL, 36);

    var vals = bars.map(function (b) { return parseFloat(b.getAttribute("data-val") || "0"); });
    var maxVal = Math.max.apply(null, vals.concat([1]));
    var plotW = w - padL - padR, plotH = h - padT - padB;
    var step = plotW / bars.length;
    var bw = Math.max(4, step - 4);

    ctx.strokeStyle = "#16130e";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padL, padT + plotH + 0.5);
    ctx.lineTo(w - padR, padT + plotH + 0.5);
    ctx.stroke();

    bars.forEach(function (b, i) {
      var val = vals[i];
      var bh = Math.max(val > 0 ? 3 : 1, (val / maxVal) * plotH);
      var x = padL + i * step + (step - bw) / 2;
      var y = padT + plotH - bh;
      ctx.fillStyle = val > 0 ? "#bf4327" : "#d6cdba";
      ctx.fillRect(x, y, bw, bh);
      var day = b.getAttribute("data-day") || String(i + 1);
      if (i === 0 || i === bars.length - 1 || (i + 1) % 5 === 0) {
        ctx.fillStyle = "#6d6454";
        ctx.font = "10px system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(day, x + bw / 2, padT + plotH + 16);
      }
    });

    var link = document.createElement("a");
    link.download = "revenue-" + (month || "report") + ".png";
    link.href = canvas.toDataURL("image/png");
    link.click();
  });
})();

// ---------------------------------------------------------------------------
// Week grid keyboard scheduling: Space/M to grab, arrows to move/resize, Enter to save
// ---------------------------------------------------------------------------
(function () {
  var grid = document.querySelector(".tg");
  if (!grid) { return; }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function hhmm(mins) { return pad2(Math.floor(mins / 60)) + ":" + pad2(mins % 60); }
  var kbdEl = null, kbdOrig = null;
  function kbdCancel() {
    if (!kbdEl || !kbdOrig) { return; }
    kbdEl.classList.remove("kbd-selected");
    if (kbdEl.parentElement !== kbdOrig.col) { kbdOrig.col.appendChild(kbdEl); }
    kbdEl.style.top = kbdOrig.top + "px";
    kbdEl.style.height = kbdOrig.height + "px";
    if (kbdOrig.bold) { kbdEl.querySelector("b").textContent = kbdOrig.bold; }
    kbdEl = null; kbdOrig = null;
  }
  function kbdStart(el) {
    if (kbdEl === el) { kbdCancel(); return; }
    kbdCancel();
    kbdEl = el;
    kbdOrig = {
      col: el.parentElement,
      top: parseFloat(el.style.top) || 0,
      height: parseFloat(el.style.height) || 60,
      bold: el.querySelector("b") ? el.querySelector("b").textContent : ""
    };
    el.classList.add("kbd-selected");
  }
  document.addEventListener("keydown", function (event) {
    if (event.metaKey || event.ctrlKey || event.altKey) { return; }
    if (event.target.closest("input, textarea, select, [contenteditable]")) { return; }
    var focused = document.activeElement;
    if (!kbdEl && focused && focused.classList && focused.classList.contains("tg-ev")) {
      if (event.key === " " || event.key === "m" || event.key === "M") {
        event.preventDefault();
        kbdStart(focused);
        return;
      }
    }
    if (!kbdEl) { return; }
    var col = kbdEl.parentElement;
    var lo = parseInt(col.getAttribute("data-lo") || "7", 10);
    var colH = col.clientHeight || 840;
    var top = parseFloat(kbdEl.style.top) || 0;
    var height = parseFloat(kbdEl.style.height) || 60;

    if (event.key === "Escape") { event.preventDefault(); kbdCancel(); return; }
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      var delta = event.key === "ArrowUp" ? -15 : 15;
      if (event.shiftKey) {
        var nh = Math.max(15, Math.min(600, Math.round((height + delta) / 15) * 15));
        kbdEl.style.height = nh + "px";
      } else {
        var nt = Math.max(0, Math.min(colH - height, Math.round((top + delta) / 15) * 15));
        kbdEl.style.top = nt + "px";
        var mins = lo * 60 + nt;
        var b = kbdEl.querySelector("b");
        if (b) { b.textContent = b.textContent.replace(/^\d{2}:\d{2}/, hhmm(mins)); }
      }
      return;
    }
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      var cols = [].slice.call(grid.querySelectorAll(".tg-col[data-date]"));
      var idx = cols.indexOf(col);
      var nextIdx = idx + (event.key === "ArrowLeft" ? -1 : 1);
      if (nextIdx >= 0 && nextIdx < cols.length) { cols[nextIdx].appendChild(kbdEl); }
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      var targetEl = kbdEl, orig = kbdOrig;
      var newCol = targetEl.parentElement;
      var newTop = parseFloat(targetEl.style.top) || 0;
      var newH = Math.max(15, Math.round((parseFloat(targetEl.style.height) || 60) / 15) * 15);
      var moved = newCol !== orig.col || Math.round(newTop) !== Math.round(orig.top);
      var resized = Math.round(newH) !== Math.round(orig.height);
      targetEl.classList.remove("kbd-selected");
      kbdEl = null; kbdOrig = null;
      if (!moved && !resized) { return; }
      var id = (targetEl.getAttribute("href") || "").split("/").pop();
      var csrf = document.querySelector('input[name="csrf"]');
      var reqs = [];
      if (moved) {
        var b1 = new FormData();
        b1.set("csrf", csrf ? csrf.value : "");
        b1.set("starts_at", newCol.getAttribute("data-date") + " " + hhmm(lo * 60 + Math.round(newTop)));
        reqs.push(fetch("/admin/classes/" + id + "/move", { method: "POST", body: b1, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); }));
      }
      if (resized) {
        var b2 = new FormData();
        b2.set("csrf", csrf ? csrf.value : "");
        b2.set("duration_min", String(newH));
        reqs.push(fetch("/admin/classes/" + id + "/resize", { method: "POST", body: b2, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); }));
      }
      Promise.all(reqs).then(function (results) {
        var bad = results.find(function (r) { return !r.ok; });
        if (bad) { window.sbToast(bad.j.message || "Error", "bad"); location.reload(); return; }
        var last = results[results.length - 1];
        window.sbToast(last.j.message || "Updated", "ok");
      }).catch(function () { window.sbToast("连接中断，请再试一次", "bad"); location.reload(); });
    }
  });
})();


// ---------------------------------------------------------------------------
// Sky switch: morning -> afternoon -> night, remembered locally.
// One button, one state. The UI theme is derived from it — night is the dark
// UI, morning and afternoon are the light UI — so dark text can never land on
// a dark sky.
// ---------------------------------------------------------------------------
(function () {
  var root = document.documentElement;
  var btn = document.getElementById("sky-toggle");

  var SKIES = ["morning", "afternoon", "night"];
  var ICON = {
    morning: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 12.5h12" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" fill="none"/><path d="M4.9 12.5a3.1 3.1 0 0 1 6.2 0" fill="currentColor"/></svg>',
    afternoon: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 12.5h12" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" fill="none"/><circle cx="8" cy="6.6" r="2.6" fill="currentColor"/><g stroke="currentColor" stroke-width="1.2" stroke-linecap="round"><path d="M8 1.6v1.1M3.6 3.9l.8.8M12.4 3.9l-.8.8"/></g></svg>',
    night: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 12.5h12" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" fill="none"/><path d="M8.4 2.9a3.5 3.5 0 1 0 3.1 4.7 3.9 3.9 0 0 1-3.1-4.7z" fill="currentColor"/><path d="M12.2 4.1l.4.9.9.4-.9.4-.4.9-.4-.9-.9-.4.9-.4z" fill="currentColor"/></svg>'
  };

  function load() { try { return localStorage.getItem("sky"); } catch (e) { return null; } }

  function clockSky() {
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) { return "night"; }
    return new Date().getHours() < 12 ? "morning" : "afternoon";
  }

  function label(mode) { return btn ? (btn.getAttribute("data-" + mode) || mode) : mode; }

  function paint(mode) {
    if (!btn) { return; }
    btn.innerHTML = ICON[mode];
    btn.title = label(mode);
    btn.setAttribute("aria-label", label(mode));
    btn.setAttribute("data-mode", mode);
  }

  function apply(mode, remember) {
    root.setAttribute("data-sky", mode);
    root.setAttribute("data-theme", mode === "night" ? "dark" : "light");
    paint(mode);
    if (remember) { try { localStorage.setItem("sky", mode); } catch (e) { /* private mode */ } }
  }

  var saved = load();
  apply(SKIES.indexOf(saved) >= 0 ? saved : clockSky(), false);

  if (btn) {
    btn.addEventListener("click", function () {
      var now = root.getAttribute("data-sky") || "morning";
      apply(SKIES[(SKIES.indexOf(now) + 1) % SKIES.length], true);
    });
  }

  // a tab left open across noon drifts on its own, unless a sky was picked
  setInterval(function () { if (!load()) { apply(clockSky(), false); } }, 60000);

  window.sbSky = { apply: apply, clear: function () { try { localStorage.removeItem("sky"); } catch (e) {} apply(clockSky(), false); } };
})();


