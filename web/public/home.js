/* JHOW BOT — home: reveal, glass nav, mascot video, pose picker and soft tilt. */
(() => {
  "use strict";
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Scroll reveal, with a small stagger inside each section. */
  const reveals = [...document.querySelectorAll(".reveal")];
  reveals.forEach((el) => {
    const siblings = [...(el.parentElement?.querySelectorAll(":scope > .reveal") ?? [])];
    const index = Math.max(0, siblings.indexOf(el));
    el.style.transitionDelay = `${Math.min(index * 70, 280)}ms`;
  });
  if ("IntersectionObserver" in window && !reduced) {
    const io = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.1 },
    );
    reveals.forEach((el) => io.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("in"));
  }

  /* Glass nav gets a stronger edge after scrolling. */
  const nav = document.querySelector(".site-nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* Hero video: retry muted autoplay after any user gesture. */
  const heroVideo = document.querySelector(".hero-video");
  const playHero = () => {
    if (!heroVideo || heroVideo.hidden || document.hidden) return;
    heroVideo.muted = true;
    heroVideo.defaultMuted = true;
    heroVideo.autoplay = true;
    heroVideo.loop = true;
    const p = heroVideo.play();
    if (p && typeof p.catch === "function") p.catch(() => {});
  };
  if (heroVideo) {
    const retry = () => {
      playHero();
      document.removeEventListener("pointerdown", retry);
      document.removeEventListener("touchstart", retry);
      document.removeEventListener("keydown", retry);
    };
    document.addEventListener("pointerdown", retry, { passive: true });
    document.addEventListener("touchstart", retry, { passive: true });
    document.addEventListener("keydown", retry);
    heroVideo.addEventListener("canplay", playHero);
    heroVideo.addEventListener("loadeddata", playHero);
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting) && !heroVideo.hidden) playHero();
        },
        { threshold: 0.05 },
      ).observe(heroVideo);
    }
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) playHero();
    });
    playHero();
  }

  /* The hero picker: principal plays the video; the four poses switch to their still. */
  const poseButtons = [...document.querySelectorAll(".pose-btn")];
  const poseName = document.getElementById("pose-name");
  const heroVariant = document.querySelector(".hero-variant");
  const selectPose = (button) => {
    poseButtons.forEach((item) => {
      const active = item === button;
      item.classList.toggle("is-active", active);
      item.setAttribute("aria-pressed", String(active));
    });
    if (poseName) poseName.textContent = button.dataset.name || "Jhow";
    if (!heroVideo || !heroVariant) return;
    const principal = button.dataset.pose === "principal";
    if (principal) {
      heroVariant.hidden = true;
      heroVideo.hidden = false;
      heroVideo.currentTime = 0;
      playHero();
      return;
    }
    heroVideo.pause();
    heroVideo.hidden = true;
    heroVariant.src = button.dataset.image || "";
    heroVariant.alt = button.dataset.name || "Mascote Jhow";
    heroVariant.hidden = false;
    heroVariant.style.animation = "none";
    void heroVariant.offsetWidth;
    heroVariant.style.animation = "";
  };
  poseButtons.forEach((button) => button.addEventListener("click", () => selectPose(button)));

  /* Cards: soft 3D tilt following the pointer. */
  const cards = [...document.querySelectorAll(".tilt")];
  for (const card of cards) {
    if (reduced) continue;
    card.addEventListener("pointermove", (event) => {
      const rect = card.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width;
      const py = (event.clientY - rect.top) / rect.height;
      card.style.setProperty("--mx", `${px * 100}%`);
      card.style.setProperty("--my", `${py * 100}%`);
      card.style.transform = `perspective(900px) rotateX(${(0.5 - py) * 4}deg) rotateY(${(px - 0.5) * 5}deg) translateY(-4px)`;
    });
    card.addEventListener("pointerleave", () => {
      card.style.transform = "";
    });
  }

  /* Far background: tiny pointer parallax on the islands and clouds. */
  const hero = document.querySelector(".hero");
  const sky = document.querySelector(".sky");
  if (hero && sky && !reduced && window.matchMedia("(pointer:fine)").matches) {
    hero.addEventListener("pointermove", (event) => {
      const rect = hero.getBoundingClientRect();
      const x = (event.clientX - rect.left) / rect.width - 0.5;
      const y = (event.clientY - rect.top) / rect.height - 0.5;
      sky.style.setProperty("--px", `${(-x * 14).toFixed(1)}px`);
      sky.style.setProperty("--py", `${(-y * 10).toFixed(1)}px`);
    });
    hero.addEventListener("pointerleave", () => {
      sky.style.setProperty("--px", "0px");
      sky.style.setProperty("--py", "0px");
    });
  }

  const year = document.getElementById("year");
  if (year) year.textContent = String(new Date().getFullYear());
})();
