/* JHOW BOT — landing interactions: reveals, parallax, tilt, nav state. */
(() => {
  "use strict";
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Scroll reveal with a small stagger inside each section. */
  const reveals = [...document.querySelectorAll(".reveal")];
  reveals.forEach((el) => {
    const siblings = [...(el.parentElement?.querySelectorAll(":scope > .reveal") ?? [])];
    const index = Math.max(0, siblings.indexOf(el));
    el.style.transitionDelay = `${Math.min(index * 80, 320)}ms`;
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
      { rootMargin: "0px 0px -8% 0px", threshold: 0.12 },
    );
    reveals.forEach((el) => io.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("in"));
  }

  /* Nav gains a stronger glass edge after scrolling. */
  const nav = document.querySelector(".nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* Hero video: always autoplay when visible; retry after any gesture if the browser blocks it. */
  const heroVideo = document.querySelector(".hero-video");
  if (heroVideo) {
    heroVideo.muted = true;
    heroVideo.defaultMuted = true;
    heroVideo.autoplay = true;
    heroVideo.loop = true;
    const playVideo = () => {
      if (document.hidden) return;
      const p = heroVideo.play();
      if (p && typeof p.catch === "function") p.catch(() => {});
    };
    const retry = () => {
      playVideo();
      document.removeEventListener("pointerdown", retry);
      document.removeEventListener("touchstart", retry);
    };
    document.addEventListener("pointerdown", retry, { passive: true });
    document.addEventListener("touchstart", retry, { passive: true });
    heroVideo.addEventListener("canplay", playVideo);
    heroVideo.addEventListener("loadeddata", playVideo);
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting)) playVideo();
        },
        { threshold: 0.05 },
      ).observe(heroVideo);
    }
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) playVideo();
    });
    playVideo();
  }

  /* Cards: pointer-follow highlight plus a soft 3D tilt. */
  const cards = [...document.querySelectorAll(".tilt")];
  for (const card of cards) {
    card.addEventListener("pointermove", (event) => {
      const rect = card.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width;
      const py = (event.clientY - rect.top) / rect.height;
      card.style.setProperty("--mx", `${px * 100}%`);
      card.style.setProperty("--my", `${py * 100}%`);
      if (reduced) return;
      card.style.transform = `perspective(800px) rotateX(${(0.5 - py) * 6}deg) rotateY(${(px - 0.5) * 8}deg) translateY(-4px)`;
    });
    card.addEventListener("pointerleave", () => {
      card.style.transform = "";
    });
  }

  /* Phone: gentle tilt that follows the pointer while hovering. */
  const frame = document.querySelector(".phone-frame");
  if (frame && !reduced) {
    frame.addEventListener("pointermove", (event) => {
      const rect = frame.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;
      frame.style.transform = `rotateY(${-12 + px * 8}deg) rotateX(${4 - py * 6}deg)`;
    });
    frame.addEventListener("pointerleave", () => {
      frame.style.transform = "";
    });
  }

  const year = document.getElementById("year");
  if (year) year.textContent = String(new Date().getFullYear());
})();
