// ---------------------------------------------------------------------------
// Flowing ink-wash background + interactive studio pet
// Paper & Ink: gentle drifting ink blobs in brand palette
// ---------------------------------------------------------------------------

// ---- sky: clouds, kites and rockets you can actually grab -------------------
// Every object is a DOM node driven by one little physics loop: it drifts with
// the wind, leans toward the pointer (and scatters when the pointer comes too
// close), and can be picked up and thrown. Let go and it goes back to following
// the pointer.
(function () {
  var host = document.getElementById("sky-life");
  if (!host) {
    host = document.createElement("div");
    host.id = "sky-life";
    host.setAttribute("aria-hidden", "true");
    document.body.appendChild(host);
  }

  var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (still) { host.style.display = "none"; return; }

  var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  var W = window.innerWidth, H = window.innerHeight;
  var objects = [];
  var pointer = { x: W * 0.5, y: H * 0.45, px: W * 0.5, py: H * 0.45, vx: 0, vy: 0, speed: 0, active: false, lastMove: -9999 };
  var grabbed = null, grabDX = 0, grabDY = 0;
  var dragLayer = document.createElement("div");
  dragLayer.id = "sky-drag";
  dragLayer.setAttribute("aria-hidden", "true");
  document.body.appendChild(dragLayer);

  function rand(a, b) { return a + Math.random() * (b - a); }

  // ---- clouds -------------------------------------------------------------
  var CLOUD_BITS = [
    [0.50, 0.62, 0.42], [0.30, 0.66, 0.30], [0.70, 0.66, 0.30],
    [0.40, 0.48, 0.30], [0.62, 0.50, 0.26], [0.50, 0.40, 0.22]
  ];

  function makeCloud(size, opacity) {
    var el = document.createElement("div");
    el.className = "sky-obj cloud";
    el.style.width = size + "px";
    el.style.height = Math.round(size * 0.62) + "px";
    el.style.opacity = opacity;
    for (var i = 0; i < CLOUD_BITS.length; i++) {
      var b = CLOUD_BITS[i];
      var dot = document.createElement("i");
      dot.style.left = (b[0] * 100) + "%";
      dot.style.top = (b[1] * 100) + "%";
      dot.style.width = (b[2] * 100) + "%";
      dot.style.height = (b[2] * 160) + "%";
      el.appendChild(dot);
    }
    return el;
  }

  var KITE_SVG = '<svg viewBox="0 0 60 96" width="100%" height="100%">' +
    '<path d="M30 2 L57 32 L30 74 L3 32 Z" fill="var(--kite)" stroke="rgba(20,18,12,.28)" stroke-width="1.5"/>' +
    '<path d="M30 2 L30 74" stroke="rgba(255,255,255,.55)" stroke-width="1.5"/>' +
    '<path d="M3 32 L57 32" stroke="rgba(255,255,255,.45)" stroke-width="1.5"/>' +
    '<path d="M30 74 q 9 9 1 18 q -8 9 1 18" fill="none" stroke="var(--kite)" stroke-width="2.4" stroke-linecap="round" opacity=".85"/>' +
    '<path d="M31 92 l 7 -6 M32 101 l -7 -5" stroke="var(--kite)" stroke-width="2" opacity=".7"/>' +
    '</svg>';

  var ROCKET_SVG = '<svg viewBox="0 0 30 62" width="100%" height="100%">' +
    '<path d="M15 1 C22 12 24 24 24 34 L6 34 C6 24 8 12 15 1 Z" fill="#f7f4ea" stroke="#16130e" stroke-width="1.6"/>' +
    '<circle cx="15" cy="19" r="4" fill="#8fc4e8" stroke="#16130e" stroke-width="1.2"/>' +
    '<path d="M6 34 L15 44 L24 34" fill="#bf4327"/>' +
    '<path d="M6 30 L1 40 L6 38 Z" fill="#bf4327"/>' +
    '<path d="M24 30 L29 40 L24 38 Z" fill="#bf4327"/>' +
    '</svg>';

  function add(obj) {
    host.appendChild(obj.el);
    obj.w = obj.el.offsetWidth || 100;      // cached: reading this every frame forces layout
    obj.h = obj.el.offsetHeight || 60;
    objects.push(obj);
    place(obj);
    return obj;
  }

  function place(o) {
    o.el.style.transform = "translate3d(" + Math.round(o.x) + "px," + Math.round(o.y) + "px,0)" +
      (o.kind === "kite" ? " rotate(" + o.tilt.toFixed(1) + "deg)" : "");
  }

  // clouds: big soft things, three depths
  var narrow = W < 700;
  for (var i = 0; i < (narrow ? 6 : 9); i++) {
    var depth = rand(0.45, 1.5);
    var size = Math.round(rand(150, 330) * depth);
    var el = makeCloud(size, rand(0.55, 0.95));
    el.style.filter = "blur(" + (size > 240 ? 9 : 5) + "px)";
    add({
      el: el, kind: "cloud", depth: depth,
      x: rand(-size * 0.3, W), y: rand(H * 0.02, H * 0.72),
      vx: rand(-0.12, 0.12) * depth, vy: 0,
      r: size * 0.5, grabbed: false
    });
  }

  // kites: a small festival. narrow screens get a row along the top instead
  var KITES = narrow
    ? [{ c: "#bf4327", s: 40, x: 0.04, y: 0.02 }, { c: "#8a5a12", s: 32, x: 0.26, y: 0.05 },
       { c: "#2e5b39", s: 36, x: 0.48, y: 0.01 }, { c: "#4b3a6b", s: 30, x: 0.70, y: 0.06 },
       { c: "#1f6f8b", s: 34, x: 0.90, y: 0.03 }]
    : [{ c: "#bf4327", s: 64, x: 0.09, y: 0.15 }, { c: "#8a5a12", s: 46, x: 0.86, y: 0.09 },
       { c: "#2e5b39", s: 38, x: 0.05, y: 0.45 }, { c: "#4b3a6b", s: 54, x: 0.93, y: 0.42 },
       { c: "#1f6f8b", s: 42, x: 0.22, y: 0.66 }, { c: "#bf4327", s: 34, x: 0.72, y: 0.72 },
       { c: "#8a5a12", s: 56, x: 0.47, y: 0.05 }];
  KITES.forEach(function (k, n) {
    var el = document.createElement("div");
    el.className = "sky-obj kite";
    el.style.width = k.s + "px";
    el.style.height = Math.round(k.s * 1.6) + "px";
    el.style.setProperty("--kite", k.c);
    el.innerHTML = KITE_SVG;
    add({
      el: el, kind: "kite", depth: 1.0 + (n % 4) * 0.12,
      x: W * k.x, y: H * k.y,
      vx: rand(-0.15, 0.15), vy: rand(-0.1, 0.1),
      r: k.s * 0.8, tilt: rand(-8, 8), grabbed: false
    });
  });

  // ---- rockets + their exhaust -------------------------------------------
  var puffs = [];
  function puff(x, y) {
    var el = document.createElement("span");
    el.className = "rocket-puff";
    el.style.transform = "translate3d(" + Math.round(x) + "px," + Math.round(y) + "px,0)";
    el.style.setProperty("--s", rand(0.6, 1.5).toFixed(2));
    host.appendChild(el);
    puffs.push({ el: el, life: 1 });
  }

  function launchRocket() {
    var el = document.createElement("div");
    el.className = "sky-obj rocket";
    el.style.width = "30px";
    el.style.height = "62px";
    el.innerHTML = ROCKET_SVG + '<span class="rocket-flame"></span>';
    var x = rand(W * 0.08, W * 0.92);
    add({
      el: el, kind: "rocket", depth: 1.3,
      x: x, y: H + 70, vx: rand(-0.25, 0.25), vy: rand(-2.6, -1.9),
      r: 30, tilt: rand(-6, 6), grabbed: false, puffed: 0
    });
  }

  // ---- pointer ------------------------------------------------------------
  function uiTarget(el) {
    return !!(el && el.closest && el.closest(
      "a,button,input,select,textarea,label,form,summary,details,.card,.calwrap,.top,.tabbar,.groupbar,.side,.toast,.pet,.pet-card,.palette,[role=button]"));
  }

  function hit(x, y) {
    var best = null, bestD = Infinity;
    for (var i = 0; i < objects.length; i++) {
      var o = objects[i];
      var cx = o.x + o.w / 2;
      var cy = o.y + o.h / 2;
      var d = Math.hypot(x - cx, y - cy);
      if (d < o.r * 1.4 && d < bestD) { best = o; bestD = d; }
    }
    return best;
  }

  document.addEventListener("pointerdown", function (e) {
    if (e.button !== 0 || uiTarget(e.target)) { return; }
    var o = hit(e.clientX, e.clientY);
    if (!o) { return; }
    grabbed = o;
    o.grabbed = true;
    o.vx = o.vy = 0;
    grabDX = e.clientX - o.x;
    grabDY = e.clientY - o.y;
    o.el.classList.add("is-held");
    dragLayer.appendChild(o.el);          // lift it above the page while held
    document.body.classList.add("sky-dragging");
  }, true);

  document.addEventListener("pointermove", function (e) {
    pointer.px = pointer.x;
    pointer.py = pointer.y;
    pointer.x = e.clientX;
    pointer.y = e.clientY;
    var delta = Math.hypot(pointer.x - pointer.px, pointer.y - pointer.py);
    var nowT = performance.now();
    // after a pause, start the speed reading fresh, or a tiny nudge would
    // inherit the speed of the last sweep and shove things away
    pointer.speed = (nowT - pointer.lastMove > 120) ? delta : pointer.speed * 0.7 + delta * 0.3;
    pointer.lastMove = nowT;
    pointer.active = true;
    pointer.vx = pointer.x - pointer.px;
    pointer.vy = pointer.y - pointer.py;
    if (!grabbed) { return; }
    grabbed.x = e.clientX - grabDX;
    grabbed.y = e.clientY - grabDY;
    place(grabbed);
  }, { passive: true });

  function release() {
    if (!grabbed) { return; }
    var o = grabbed;
    o.vx = Math.max(-26, Math.min(26, pointer.vx * 0.85));
    o.vy = Math.max(-26, Math.min(26, pointer.vy * 0.85));
    o.grabbed = false;
    o.el.classList.remove("is-held");
    host.appendChild(o.el);               // back behind the page
    grabbed = null;
    document.body.classList.remove("sky-dragging");
  }
  document.addEventListener("pointerup", release);
  document.addEventListener("pointercancel", release);

  // ---- physics ------------------------------------------------------------
  var raf = 0, running = false, last = 0, nextRocket = 0;
  var now0 = performance.now();

  function step(now) {
    raf = requestAnimationFrame(step);
    if (now - last < 33) { return; }
    last = now;
    var t = (now - now0) / 1000;

    for (var i = objects.length - 1; i >= 0; i--) {
      var o = objects[i];
      var w = o.w, h = o.h;

      if (!o.grabbed) {
        // wind
        o.vx += Math.sin(t * 0.5 + i) * 0.035 * o.depth;
        o.vy += Math.cos(t * 0.37 + i * 1.7) * 0.028 * o.depth;

        // the pointer only stirs the sky while it is actually moving:
        // still for a moment -> the objects just drift on their own
        var cx = o.x + w / 2, cy = o.y + h / 2;
        var dx = pointer.x - cx, dy = pointer.y - cy;
        var d = Math.max(1, Math.hypot(dx, dy));
        var idleFor = (now - pointer.lastMove) / 1000;
        if (pointer.active && idleFor < 1.1) {
          var stir = Math.min(1, pointer.speed / 14);        // 0 = hovering, 1 = sweeping
          var near = o.kind === "cloud" ? 300 : 160;
          var reach = o.kind === "cloud" ? 1200 : 1000;
          var f = 0;
          if (stir > 0.55) {
            // a fast sweep blows things out of the way
            if (d < near) { f -= (1 - d / near) * (o.kind === "cloud" ? 1.8 : 2.2) * stir; }
          } else if (stir > 0.06) {
            // moving gently: they lean toward the hand, which makes them easy to catch
            if (d < reach) { f += (1 - d / reach) * (o.kind === "cloud" ? 0.12 : 0.26) * o.depth * stir; }
          }
          // practically still: no force at all, the sky drifts on its own
          o.vx += (dx / d) * f;
          o.vy += (dy / d) * f;
        }

        if (o.kind === "rocket") { o.vy += -0.012; }

        o.vx *= 0.93;
        o.vy *= 0.93;
        o.x += o.vx;
        o.y += o.vy;

        if (o.kind === "kite") {
          o.tilt += (o.vx * 1.6 - o.tilt * 0.06);
          o.tilt = Math.max(-26, Math.min(26, o.tilt));
        }
      }

      // wrap the sky, retire the rockets
      if (o.kind === "rocket") {
        o.puffed += 1;
        if (o.puffed % 2 === 0) { puff(o.x + w / 2, o.y + h * 0.86); }
        if (o.y < -140) {
          o.el.remove();
          objects.splice(i, 1);
          continue;
        }
      } else {
        if (o.x > W + w * 0.6) { o.x = -w * 0.6; }
        if (o.x < -w * 0.6) { o.x = W + w * 0.6; }
        if (o.y > H + h * 0.4) { o.y = H * 0.2; }
        if (o.y < -h * 0.6) { o.y = H * 0.55; }
      }

      if (!o.grabbed) { place(o); }
    }

    // keep the sky life from stacking on one spot
    for (var a = 0; a < objects.length; a++) {
      var A = objects[a];
      if (A.kind === "rocket") { continue; }
      for (var b2 = a + 1; b2 < objects.length; b2++) {
        var B = objects[b2];
        if (B.kind === "rocket") { continue; }
        var ax = A.x + A.w / 2, ay = A.y + A.h / 2;
        var bx = B.x + B.w / 2, by = B.y + B.h / 2;
        var dx2 = bx - ax, dy2 = by - ay;
        var dd = Math.hypot(dx2, dy2) || 1;
        var minD = (A.r + B.r) * 0.5;
        if (dd < minD) {
          var f2 = (1 - dd / minD) * 0.55;
          A.vx -= (dx2 / dd) * f2; A.vy -= (dy2 / dd) * f2;
          B.vx += (dx2 / dd) * f2; B.vy += (dy2 / dd) * f2;
        }
      }
    }

    // exhaust fades on its own
    for (var p = puffs.length - 1; p >= 0; p--) {
      var q = puffs[p];
      q.life -= 0.028;
      if (q.life <= 0) {
        q.el.remove();
        puffs.splice(p, 1);
      } else {
        q.el.style.opacity = (q.life * 0.55).toFixed(2);
        q.el.style.scale = (1 + (1 - q.life) * 0.9).toFixed(2);
      }
    }

    // keep a few rockets in the air
    var flying = objects.filter(function (o) { return o.kind === "rocket"; }).length;
    if (now > nextRocket && flying < 4) {
      launchRocket();
      nextRocket = now + rand(1800, 3600);
    }
  }

  running = true;
  step(now0);
  launchRocket();

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { cancelAnimationFrame(raf); running = false; }
    else if (!running) { running = true; last = 0; step(performance.now()); }
  });

  window.addEventListener("resize", function () {
    W = window.innerWidth;
    H = window.innerHeight;
    objects.forEach(function (o) {
      o.x = Math.min(o.x, W - 40);
      o.y = Math.min(o.y, H - 40);
    });
  });
})();

// ---- night sky: stars and a moon -------------------------------------------
(function () {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }
  // built once for every page; CSS decides whether it is night or not

  var layer = document.createElement("div");
  layer.id = "sky-night";
  layer.setAttribute("aria-hidden", "true");

  var moon = document.createElement("div");
  moon.className = "moon";
  layer.appendChild(moon);

  for (var i = 0; i < 70; i++) {
    var s = document.createElement("span");
    s.className = "star";
    s.style.left = (Math.random() * 100) + "%";
    s.style.top = (Math.random() * 78) + "%";
    s.style.width = s.style.height = (Math.random() < 0.15 ? 2.5 : 1.6) + "px";
    s.style.animationDelay = (Math.random() * 6).toFixed(2) + "s";
    s.style.animationDuration = (3 + Math.random() * 5).toFixed(2) + "s";
    s.style.opacity = (0.3 + Math.random() * 0.7).toFixed(2);
    layer.appendChild(s);
  }
  document.body.appendChild(layer);
})();

// ---- the sun: one element, CSS decides where it sits by time of day --------
(function () {
  if (document.getElementById("sky-sun")) { return; }
  var sun = document.createElement("div");
  sun.id = "sky-sun";
  sun.setAttribute("aria-hidden", "true");
  document.body.appendChild(sun);
})();

// ---- interactive pet: a little ink-blob studio mascot ----
(function () {
  var pet = document.getElementById("pet");
  if (!pet) return;

  var body = pet.querySelector(".pet-body");
  var eyeL = pet.querySelector(".pet-eye.left");
  var eyeR = pet.querySelector(".pet-eye.right");
  var mouth = pet.querySelector(".pet-mouth");
  var msg = pet.querySelector(".pet-msg");
  var shadow = pet.querySelector(".pet-shadow");

  // ---- geometry ------------------------------------------------------------
  // The pet is placed with a transform, so it can sit anywhere on screen.
  //   mode "auto" -> the familiar spot: left gutter on wide screens, the top bar
  //                  on narrow ones
  //   mode "free" -> the visitor dropped it somewhere; it stays right there and
  //                  the spot is remembered for next time
  var narrowMQ = window.matchMedia("(max-width: 1099px)");
  var headerIn = document.querySelector(".top .in");
  var homeNext = pet.nextSibling;
  var mode = "auto";
  var px = 0, py = 0;                       // top-left corner, viewport pixels
  var targetX = 0;
  var POS_KEY = "pet.pos";

  function size() {
    var r = pet.getBoundingClientRect();
    return { w: r.width || 48, h: r.height || 56 };
  }

  function clamp() {
    var s = size();
    px = Math.max(0, Math.min(Math.max(0, window.innerWidth - s.w), px));
    py = Math.max(0, Math.min(Math.max(0, window.innerHeight - s.h), py));
  }

  // the usual spot: the left gutter, clear of the 720px content column
  function home() {
    var s = size();
    var col = document.querySelector(".narrow");
    var edge = col ? col.getBoundingClientRect().left : window.innerWidth;
    return {
      x: Math.max(16, Math.min(edge - s.w - 30, window.innerWidth - s.w - 16)),
      y: window.innerHeight - s.h - 40
    };
  }

  function place() {
    if (pet.getAttribute("data-dock") === "inline") { pet.style.transform = ""; return; }
    clamp();
    pet.style.transform = "translate3d(" + Math.round(px) + "px," + Math.round(py) + "px,0)";
    var s = size();
    // the card and the bubble lean away from whichever edge is close
    pet.setAttribute("data-flip", py < window.innerHeight * 0.45 ? "down" : "up");
    pet.setAttribute("data-side", px + s.w / 2 > window.innerWidth - 130 ? "right" : "left");
  }

  function dock() {
    if (mode === "free") { return; }
    if (narrowMQ.matches && headerIn) {
      pet.setAttribute("data-dock", "inline");
      if (pet.parentNode !== headerIn) { headerIn.insertBefore(pet, headerIn.lastElementChild); }
      pet.style.transform = "";
    } else {
      pet.removeAttribute("data-dock");
      if (pet.parentNode !== pet.ownerDocument.body) { pet.ownerDocument.body.insertBefore(pet, homeNext); }
      var h = home();
      px = h.x; py = h.y;
      place();
    }
  }
  function floating() { return pet.getAttribute("data-dock") !== "inline"; }

  function saved() {
    try {
      var v = JSON.parse(localStorage.getItem(POS_KEY) || "null");
      if (v && typeof v.fx === "number" && typeof v.fy === "number") { return v; }
    } catch (e) { /* private mode */ }
    return null;
  }

  function remember() {
    try {
      localStorage.setItem(POS_KEY, JSON.stringify({
        fx: px / Math.max(1, window.innerWidth),
        fy: py / Math.max(1, window.innerHeight)
      }));
    } catch (e) { /* private mode */ }
  }

  function forget() {
    try { localStorage.removeItem(POS_KEY); } catch (e) { /* private mode */ }
  }

  // put it back where it belongs (drop it on the top bar, or double-click)
  function sendHome() {
    mode = "auto";
    pet.removeAttribute("data-dock");
    forget();
    dock();
  }

  var state = "idle"; // idle, walking, sleeping, happy
  var stateTimer = 0;
  var frame = 0;
  var direction = 1; // 1 = right, -1 = left
  var clickCount = 0;
  var sleepZ = 0;

  var zh = (document.documentElement.lang || "en").toLowerCase().indexOf("zh") === 0;
  var messages = zh
    ? { greet: ["嗨！", "你好"], pet: ["呼噜", "嘻嘻", "再来一次"], sleep: ["zzz", "…"], walk: ["♪", "~"] }
    : { greet: ["Hi!", "Hello"], pet: ["purr", "hehe", "again"], sleep: ["zzz", "…"], walk: ["♪", "~"] };

  function pick(arr) { return arr[Math.floor(Math.random() * arr.length)]; }

  function showMsg(text) {
    msg.textContent = text;
    msg.hidden = false;
    msg.classList.remove("pet-msg-out");
    clearTimeout(msg._timer);
    msg._timer = setTimeout(function () {
      msg.classList.add("pet-msg-out");
      setTimeout(function () { msg.hidden = true; }, 350);
    }, 2200);
  }

  function setState(s, dur) {
    state = s;
    stateTimer = dur || 0;
    pet.setAttribute("data-state", s);
    if (s === "happy") {
      mouth.classList.add("smile");
      showMsg(pick(messages.pet));
    } else if (s === "sleeping") {
      mouth.classList.remove("smile");
    } else {
      mouth.classList.remove("smile");
    }
  }

  // initial greeting after a moment
  setTimeout(function () { showMsg(pick(messages.greet)); }, 1800);

  // growth shows on the body itself: collar from Lv.3, mark + glow from Lv.5
  if (location.pathname.indexOf("/me") === 0) {
    fetch("/me/pet", { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); })
      .then(function (state) {
        pet.setAttribute("data-tier", state.level >= 5 ? "3" : (state.level >= 3 ? "2" : "1"));
      })
      .catch(function () { /* not signed in: keep the plain blob */ });
  }

  // other modules can make the pet react to what just happened
  window.sbPetSay = function (kind) {
    var lines = zh
      ? { booked: "约好啦！", cancelled: "已取消", waitlisted: "排队中", hi: "嗨！" }
      : { booked: "Booked!", cancelled: "Cancelled", waitlisted: "On the list", hi: "Hi!" };
    if (!lines[kind]) { return; }
    setState("happy", 90);
    showMsg(lines[kind]);
  };

  // click / tap
  pet.addEventListener("click", function (e) {
    if (suppressClick) { e.stopPropagation(); return; }
    e.stopPropagation();
    clickCount++;
    setState("happy", 90);
    // bounce
    body.classList.remove("pet-bounce");
    void body.offsetWidth;
    body.classList.add("pet-bounce");
    if (clickCount % 5 === 0) {
      showMsg("x" + clickCount);
    }
    toggleCard();
  });

  pet.addEventListener("dblclick", function (e) {
    if (e.target.closest(".pet-card")) { return; }
    e.preventDefault();
    sendHome();
    showMsg(zh ? "回到原位" : "Back home");
  });

  // ---- the card behind the pet: check in, feed, watch the streak ----
  var card = null, busy = false;

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function buildCard() {
    card = document.createElement("div");
    card.className = "pet-card";
    card.hidden = true;
    card.innerHTML =
      '<div class="pet-card-h"><b></b><span></span></div>' +
      '<div class="pet-bar"><i></i></div>' +
      '<div class="pet-meta"><span class="s"></span><span class="t"></span></div>' +
      '<div class="pet-actions">' +
        '<button type="button" data-act="checkin"></button>' +
        '<button type="button" class="ghost" data-act="feed"></button>' +
      '</div>';
    pet.appendChild(card);
    card.addEventListener("click", function (e) {
      e.stopPropagation();
      var btn = e.target.closest("[data-act]");
      if (btn) { act(btn.getAttribute("data-act")); }
    });
    return card;
  }

  function paint(state) {
    if (!card) { return; }
    var l = state.labels || {};
    card.querySelector(".pet-card-h b").textContent = state.title || "";
    card.querySelector(".pet-card-h span").textContent = l.level || ("Lv." + state.level);
    card.querySelector(".pet-bar i").style.width =
      Math.round(100 * (state.max_level ? 1 : state.xp_into / state.xp_need)) + "%";
    card.querySelector(".pet-meta .s").textContent = l.streak || "";
    card.querySelector(".pet-meta .t").textContent = l.treats || "";
    var check = card.querySelector('[data-act="checkin"]');
    var feed = card.querySelector('[data-act="feed"]');
    check.textContent = state.checked_today ? (l.checked || "Checked in") : (l.checkin || "Check in");
    check.disabled = !!state.checked_today;
    feed.textContent = l.feed || "Feed";
    feed.disabled = !state.treats;
  }

  function load() {
    fetch("/me/pet", { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); })
      .then(paint)
      .catch(function () { /* offline: the card just stays as it was */ });
  }

  function act(kind) {
    if (busy) { return; }
    busy = true;
    card.classList.add("is-busy");
    var data = new FormData();
    data.set("csrf", csrfToken());
    fetch("/me/pet/" + kind, {
      method: "POST", body: data, credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" }
    })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, json: j }; }); })
      .then(function (res) {
        if (window.sbToast) { window.sbToast(res.json.message || "", res.ok ? "ok" : "bad"); }
        if (res.ok) { load(); }            // the POST payload has no labels; reload the card
        else if (res.json.pet) { paint(res.json.pet); }
        if (res.ok) {
          setState("happy", 90);
          showMsg(kind === "feed" ? (zh ? "好吃！" : "yum!") : (zh ? "打卡啦" : "checked in"));
        }
      })
      .catch(function () {
        if (window.sbToast) { window.sbToast(zh ? "连接中断，请再试一次" : "Connection lost, try again", "bad"); }
      })
      .then(function () { busy = false; card.classList.remove("is-busy"); });
  }

  function toggleCard() {
    if (!card) { buildCard(); }
    if (card.hidden) {
      card.hidden = false;
      load();
    } else {
      card.hidden = true;
    }
  }

  document.addEventListener("click", function (e) {
    if (card && !card.hidden && !e.target.closest("#pet")) { card.hidden = true; }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && card && !card.hidden) { card.hidden = true; }
  });

  // ---- drag it anywhere ----------------------------------------------------
  // A press only becomes a drag after 5px of travel, so tapping the pet still
  // opens the card. A docked pet is lifted out of the top bar on that first move.
  var press = null, grabDX = 0, grabDY = 0, isDragging = false, suppressClick = false;

  function lift() {
    var before = pet.getBoundingClientRect();
    mode = "free";
    pet.setAttribute("data-dock", "free");
    if (pet.parentNode !== document.body) { document.body.appendChild(pet); }
    var after = pet.getBoundingClientRect();
    // keep the blob under the finger even if it grew on the way out of the bar
    px = before.left + before.width / 2 - after.width / 2;
    py = before.top + before.height / 2 - after.height / 2;
    place();
    grabDX = press.x - px;
    grabDY = press.y - py;
  }

  pet.addEventListener("pointerdown", function (e) {
    // pressing a button inside the card must not start a drag
    if (e.target.closest(".pet-card")) { return; }
    if (e.pointerType === "mouse" && e.button !== 0) { return; }
    press = { x: e.clientX, y: e.clientY, lifted: false };
    pet.setPointerCapture(e.pointerId);
    e.preventDefault();
  });

  document.addEventListener("pointermove", function (e) {
    if (!press) {
      // eyes follow cursor
      var rect = body.getBoundingClientRect();
      var cx = rect.left + rect.width / 2;
      var cy = rect.top + rect.height / 2;
      var ex = (e.clientX - cx) / window.innerWidth;
      var ey = (e.clientY - cy) / window.innerHeight;
      eyeL.style.transform = "translate(" + (ex * 3) + "px," + (ey * 2) + "px)";
      eyeR.style.transform = "translate(" + (ex * 3) + "px," + (ey * 2) + "px)";
      return;
    }
    if (!press.lifted) {
      if (Math.abs(e.clientX - press.x) < 5 && Math.abs(e.clientY - press.y) < 5) { return; }
      lift();
      press.lifted = true;
      isDragging = true;
      pet.classList.add("pet-grabbed");
      document.body.classList.add("pet-dragging");
    }
    px = e.clientX - grabDX;
    py = e.clientY - grabDY;
    place();
  });

  function endDrag() {
    if (!press) { return; }
    var lifted = press.lifted;
    press = null;
    if (!lifted) { return; }               // it was a tap: the click handler takes it
    isDragging = false;
    pet.classList.remove("pet-grabbed");
    document.body.classList.remove("pet-dragging");
    suppressClick = true;
    setTimeout(function () { suppressClick = false; }, 80);
    // dropped on the top bar -> back to its usual spot
    if (py < 52) { sendHome(); showMsg(zh ? "回到原位" : "Back home"); return; }
    remember();
    setState("happy", 90);
  }
  document.addEventListener("pointerup", endDrag);
  document.addEventListener("pointercancel", endDrag);

  // AI loop — paused while the tab is in the background
  var loopTimer = setInterval(function () {
    if (document.hidden) { return; }
    if (isDragging) return;
    frame++;
    if (stateTimer > 0) { stateTimer--; return; }

    var roll = Math.random();
    if (!floating()) {
      // docked in the header: idle / sleep / happy only, no wandering
      if (state === "idle" && roll < 0.06) {
        setState("sleeping", 180 + Math.floor(Math.random() * 120));
      }
      return;
    }
    if (mode === "free") {
      // placed by the visitor: it stays put, but it still naps and stretches
      if (state === "idle" && roll < 0.05) {
        setState("sleeping", 180 + Math.floor(Math.random() * 120));
        sleepZ = 0;
      }
      if (state === "sleeping") {
        sleepZ++;
        if (sleepZ % 60 === 0) showMsg(pick(messages.sleep));
        body.style.transform = "scaleX(" + direction + ") scaleY(" + (0.92 + Math.sin(frame * 0.08) * 0.03) + ")";
      }
      return;
    }
    if (state === "idle") {
      if (roll < 0.2) {
        // start walking
        direction = Math.random() > 0.5 ? 1 : -1;
        var limit = home().x;
        targetX = Math.max(16, Math.min(limit, px + direction * (80 + Math.random() * 160)));
        setState("walking", 0);
        if (Math.random() < 0.3) showMsg(pick(messages.walk));
      } else if (roll < 0.28) {
        setState("sleeping", 180 + Math.floor(Math.random() * 120));
        sleepZ = 0;
      }
    } else if (state === "walking") {
      var speed = 0.8;
      var diff = targetX - px;
      if (Math.abs(diff) < 2) {
        setState("idle", 30 + Math.floor(Math.random() * 60));
      } else {
        px += (diff > 0 ? speed : -speed);
        direction = diff > 0 ? 1 : -1;
        place();
        body.style.transform = "scaleX(" + direction + ") translateY(" + (Math.sin(frame * 0.3) * 1.5) + "px)";
        shadow.style.transform = "scaleX(" + (1 + Math.sin(frame * 0.3) * 0.06) + ")";
      }
    } else if (state === "sleeping") {
      sleepZ++;
      if (sleepZ % 60 === 0) showMsg(pick(messages.sleep));
      body.style.transform = "scaleX(" + direction + ") scaleY(" + (0.92 + Math.sin(frame * 0.08) * 0.03) + ")";
    } else if (state === "happy") {
      body.style.transform = "scaleX(" + direction + ")";
    }
  }, 1000 / 30);

  // start where it was left last time, otherwise in its usual spot
  var keep = saved();
  if (keep) {
    mode = "free";
    pet.setAttribute("data-dock", "free");
    if (pet.parentNode !== document.body) { document.body.appendChild(pet); }
    px = keep.fx * window.innerWidth;
    py = keep.fy * window.innerHeight;
    place();
  } else {
    dock();
  }
  // the transition is only wanted for the stroll, not for the first paint
  requestAnimationFrame(function () { pet.classList.add("is-placed"); });

  window.addEventListener("resize", function () {
    if (mode === "free") { place(); } else { dock(); }
  });

  setState("idle", 60);

  // only reduced-motion turns it off now; narrow screens keep it, docked in the header
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    clearInterval(loopTimer);
    pet.style.display = "none";
  }
})();
