// ---------------------------------------------------------------------------
// Flowing ink-wash background + interactive studio pet
// Paper & Ink: gentle drifting ink blobs in brand palette
// ---------------------------------------------------------------------------

// ---- flowing background ----
(function () {
  var canvas = document.getElementById("flow-bg");
  if (!canvas) return;
  var ctx = canvas.getContext("2d");
  var dpr = Math.min(window.devicePixelRatio || 1, 2);
  var W, H;

  function resize() {
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = W + "px";
    canvas.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();
  window.addEventListener("resize", resize);

  // detect dark mode
  var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  // blobs: soft coloured circles that drift
  var blobs = [];
  var BLOB_COUNT = 7;
  var palette = dark
    ? ["rgba(232,103,74,.07)", "rgba(143,199,154,.06)", "rgba(224,176,98,.05)", "rgba(240,128,106,.06)", "rgba(100,140,180,.04)"]
    : ["rgba(191,67,39,.045)", "rgba(46,91,57,.035)", "rgba(138,90,18,.03)", "rgba(191,67,39,.03)", "rgba(80,120,160,.025)"];

  for (var i = 0; i < BLOB_COUNT; i++) {
    blobs.push({
      x: Math.random() * W,
      y: Math.random() * H,
      r: 120 + Math.random() * 220,
      vx: (Math.random() - 0.5) * 0.25,
      vy: (Math.random() - 0.5) * 0.18,
      color: palette[i % palette.length],
      phase: Math.random() * Math.PI * 2
    });
  }

  var mouseX = W / 2, mouseY = H / 2;
  document.addEventListener("mousemove", function (e) { mouseX = e.clientX; mouseY = e.clientY; });

  var t = 0;
  var raf, lastDraw = 0;
  function draw(now) {
    raf = requestAnimationFrame(draw);
    // ~30fps is plenty for slow drifting blobs and halves the battery cost
    if (now && now - lastDraw < 33) { return; }
    if (now) { lastDraw = now; }
    t += 0.008;
    ctx.clearRect(0, 0, W, H);

    for (var i = 0; i < blobs.length; i++) {
      var b = blobs[i];
      // gentle drift + sine wobble
      b.x += b.vx + Math.sin(t + b.phase) * 0.15;
      b.y += b.vy + Math.cos(t * 0.7 + b.phase) * 0.12;

      // subtle mouse repulsion
      var dx = b.x - mouseX, dy = b.y - mouseY;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist < 300) {
        var force = (300 - dist) / 300 * 0.08;
        b.x += dx / dist * force;
        b.y += dy / dist * force;
      }

      // wrap around
      if (b.x < -b.r) b.x = W + b.r;
      if (b.x > W + b.r) b.x = -b.r;
      if (b.y < -b.r) b.y = H + b.r;
      if (b.y > H + b.r) b.y = -b.r;

      // pulsating radius
      var r = b.r + Math.sin(t * 1.2 + b.phase) * 20;

      ctx.beginPath();
      var grad = ctx.createRadialGradient(b.x, b.y, 0, b.x, b.y, r);
      grad.addColorStop(0, b.color);
      grad.addColorStop(1, "transparent");
      ctx.fillStyle = grad;
      ctx.arc(b.x, b.y, r, 0, Math.PI * 2);
      ctx.fill();
    }

  }

  // respect reduced motion
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    canvas.style.display = "none";
  } else {
    draw();
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) { cancelAnimationFrame(raf); }
      else { draw(); }
    });
  }
})();

// ---- interactive pet: a little ink-blob studio mascot ----
(function () {
  var pet = document.getElementById("pet");
  if (!pet) return;

  // wide screens: float in the left gutter. narrow screens: dock into the top bar,
  // where it is part of the layout and cannot cover anything.
  var narrowMQ = window.matchMedia("(max-width: 1099px)");
  var headerIn = document.querySelector(".top .in");
  var homeNext = pet.nextSibling;

  function dock() {
    if (narrowMQ.matches && headerIn) {
      pet.setAttribute("data-dock", "inline");
      if (pet.parentNode !== headerIn) { headerIn.insertBefore(pet, headerIn.lastElementChild); }
      pet.style.left = "";
      pet.style.bottom = "";
    } else {
      pet.removeAttribute("data-dock");
      if (pet.parentNode !== pet.ownerDocument.body) { pet.ownerDocument.body.insertBefore(pet, homeNext); }
    }
  }
  function floating() { return pet.getAttribute("data-dock") !== "inline"; }
  dock();
  if (narrowMQ.addEventListener) { narrowMQ.addEventListener("change", dock); }
  else if (narrowMQ.addListener) { narrowMQ.addListener(dock); }

  var body = pet.querySelector(".pet-body");
  var eyeL = pet.querySelector(".pet-eye.left");
  var eyeR = pet.querySelector(".pet-eye.right");
  var mouth = pet.querySelector(".pet-mouth");
  var msg = pet.querySelector(".pet-msg");
  var shadow = pet.querySelector(".pet-shadow");

  // keep the pet inside the left gutter, clear of the 720px content column
  function limitRight() {
    var col = document.querySelector(".narrow");
    var edge = col ? col.getBoundingClientRect().left : window.innerWidth;
    return Math.max(40, edge - 78);
  }

  // position
  var posX = Math.max(24, limitRight() - 120), posY = 0;
  var targetX = posX;
  var state = "idle"; // idle, walking, sleeping, happy
  var stateTimer = 0;
  var frame = 0;
  var direction = 1; // 1 = right, -1 = left
  var clickCount = 0;
  var sleepZ = 0;
  var dragOffset = null;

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
    if (dragOffset) return;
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

  // drag
  var isDragging = false, startDragX = 0;
  pet.addEventListener("pointerdown", function (e) {
    // pressing a button inside the card must not start a drag: pointer capture
    // would retarget the click to the pet and the button would never fire
    if (e.target.closest(".pet-card")) { return; }
    if (!floating()) { return; }
    isDragging = true;
    startDragX = e.clientX - posX;
    pet.setPointerCapture(e.pointerId);
    pet.classList.add("pet-grabbed");
    e.preventDefault();
  });
  document.addEventListener("pointermove", function (e) {
    if (!isDragging) {
      // eyes follow cursor
      var rect = body.getBoundingClientRect();
      var cx = rect.left + rect.width / 2;
      var cy = rect.top + rect.height / 2;
      var dx = (e.clientX - cx) / window.innerWidth;
      var dy = (e.clientY - cy) / window.innerHeight;
      eyeL.style.transform = "translate(" + (dx * 3) + "px," + (dy * 2) + "px)";
      eyeR.style.transform = "translate(" + (dx * 3) + "px," + (dy * 2) + "px)";
      return;
    }
    posX = Math.max(0, Math.min(limitRight(), e.clientX - startDragX));
    pet.style.left = posX + "px";
  });
  document.addEventListener("pointerup", function () {
    if (isDragging) {
      isDragging = false;
      pet.classList.remove("pet-grabbed");
      targetX = posX;
      showMsg(pick(messages.pet));
    }
  });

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
    if (state === "idle") {
      if (roll < 0.2) {
        // start walking
        direction = Math.random() > 0.5 ? 1 : -1;
        targetX = Math.max(20, Math.min(limitRight(), posX + direction * (80 + Math.random() * 160)));
        setState("walking", 0);
        if (Math.random() < 0.3) showMsg(pick(messages.walk));
      } else if (roll < 0.28) {
        setState("sleeping", 180 + Math.floor(Math.random() * 120));
        sleepZ = 0;
      }
    } else if (state === "walking") {
      var speed = 0.8;
      var diff = targetX - posX;
      if (Math.abs(diff) < 2) {
        setState("idle", 30 + Math.floor(Math.random() * 60));
      } else {
        posX += (diff > 0 ? speed : -speed);
        direction = diff > 0 ? 1 : -1;
        pet.style.left = posX + "px";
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

  // set initial position
  pet.style.left = posX + "px";
  setState("idle", 60);

  // only reduced-motion turns it off now; narrow screens keep it, docked in the header
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    clearInterval(loopTimer);
    pet.style.display = "none";
  }
})();
