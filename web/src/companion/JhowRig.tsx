import { useEffect, useRef } from "react";

/** Whether an avatar value is the built-in JHOW look this rig renders. */
export function isJhowAvatar(value: string | null | undefined): boolean {
  return value === "pet:orange-cat";
}

/**
 * The chat agent as a small full-body rig cut from the landing art: body, both arms, head,
 * eyes and the mechanical lids. It blinks, looks around, follows the pointer and sways its
 * arms; while busy it looks down. Small WebP layers, one RAF at 30 fps per visible instance,
 * paused off screen or hidden, still under reduced motion.
 */
export function JhowRig({ size, busy = false, className = "" }: { size: number; busy?: boolean; className?: string }) {
  const root = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLDivElement>(null);
  const eyes = useRef<HTMLImageElement>(null);
  const lids = useRef<HTMLImageElement>(null);
  const armL = useRef<HTMLImageElement>(null);
  const armR = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const host = root.current;
    const headEl = head.current;
    const eyesEl = eyes.current;
    const lidsEl = lids.current;
    const leftEl = armL.current;
    const rightEl = armR.current;
    if (!host || !headEl || !eyesEl || !lidsEl || !leftEl || !rightEl) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const BLINK = { close: 110, hold: 40, open: 190 };
    const BLINK_MS = BLINK.close + BLINK.hold + BLINK.open;
    const smooth = (p: number) => p * p * (3 - 2 * p);
    const MIN_FRAME = 1000 / 30;
    let raf = 0;
    let start = performance.now();
    let lastFrame = 0;
    let pausedAt = 0;
    let visible = true;
    let lookX = 0;
    let lookY = 0;
    let targetX = 0;
    let targetY = 0;
    let pointer = false;
    let lastPointer = 0;
    let nextBlink = start + 1200 + Math.random() * 900;
    let blinkStart = -1;

    const blinkAt = (now: number) => {
      if (blinkStart < 0) return 0;
      const t = now - blinkStart;
      if (t >= BLINK_MS) return 0;
      if (t < BLINK.close) return smooth(t / BLINK.close);
      if (t < BLINK.close + BLINK.hold) return 1;
      return 1 - smooth((t - BLINK.close - BLINK.hold) / BLINK.open);
    };

    const frame = (now: number) => {
      if (now - lastFrame < MIN_FRAME) {
        raf = requestAnimationFrame(frame);
        return;
      }
      lastFrame = now;
      const t = now - start;
      if (pointer && now - lastPointer > 2600) pointer = false;
      const glance = pointer ? 0 : Math.sin((t / 7200) * Math.PI * 2) * 0.45;
      const tx = pointer ? targetX : glance;
      const ty = busy ? 0.3 : pointer ? targetY : 0;
      lookX += (tx - lookX) * 0.12;
      lookY += (ty - lookY) * 0.12;

      eyesEl.style.transform = `translate(${(lookX * size * 0.06).toFixed(2)}px, ${(lookY * size * 0.045).toFixed(2)}px)`;
      const sway = Math.sin((t / 5600) * Math.PI * 2 + 0.6) * 1.1;
      headEl.style.transform = `translateX(${(lookX * size * 0.045).toFixed(2)}px) rotate(${(sway + lookX * 3).toFixed(2)}deg)`;

      const cycle = 12000;
      const ap = ((t % cycle) + cycle) % cycle / cycle;
      let stretch = 0;
      if (ap > 0.6 && ap < 0.78) stretch = Math.sin(((ap - 0.6) / 0.18) * Math.PI) * 2.2;
      const idle = Math.sin((t / 5200) * Math.PI * 2) * 2.2;
      leftEl.style.transform = `rotate(${(-(idle + stretch)).toFixed(2)}deg)`;
      rightEl.style.transform = `rotate(${(idle * 0.8 + stretch).toFixed(2)}deg)`;
      host.style.transform = `translateY(${(Math.sin((t / 4200) * Math.PI * 2) * 0.4).toFixed(2)}px)`;

      if (now >= nextBlink && blinkStart < 0) {
        blinkStart = now;
        nextBlink = now + (busy ? 2600 : 3200) + Math.random() * 1800;
      }
      if (blinkStart >= 0 && now - blinkStart > BLINK_MS) blinkStart = -1;
      lidsEl.style.transform = `scaleY(${blinkAt(now).toFixed(3)})`;
      raf = requestAnimationFrame(frame);
    };
    const play = () => {
      if (!raf && visible && !document.hidden) raf = requestAnimationFrame(frame);
    };
    const pause = () => {
      if (raf) {
        cancelAnimationFrame(raf);
        raf = 0;
        pausedAt = performance.now();
      }
      if (pausedAt) {
        start += performance.now() - pausedAt;
        pausedAt = 0;
      }
    };

    const onPointer = (event: PointerEvent) => {
      targetX = Math.max(-0.7, Math.min(0.7, (event.clientX / window.innerWidth - 0.5) * 1.6));
      targetY = Math.max(-0.7, Math.min(0.7, (event.clientY / window.innerHeight - 0.42) * 1.6));
      pointer = true;
      lastPointer = performance.now();
    };
    window.addEventListener("pointermove", onPointer, { passive: true });
    const observer = "IntersectionObserver" in window
      ? new IntersectionObserver((entries) => {
          visible = entries.some((entry) => entry.isIntersecting);
          if (visible) {
            pausedAt = 0;
            play();
          } else pause();
        }, { threshold: 0.05 })
      : null;
    observer?.observe(host);
    const onVisibility = () => {
      if (document.hidden) pause();
      else {
        pausedAt = 0;
        play();
      }
    };
    document.addEventListener("visibilitychange", onVisibility);
    play();

    return () => {
      cancelAnimationFrame(raf);
      observer?.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pointermove", onPointer);
      headEl.style.transform = "";
      eyesEl.style.transform = "";
      lidsEl.style.transform = "";
      leftEl.style.transform = "";
      rightEl.style.transform = "";
      host.style.transform = "";
    };
  }, [busy, size]);

  return (
    <div ref={root} className={`jhow-rig ${className}`.trim()} style={{ width: size, height: size }} aria-hidden="true">
      <img className="jhow-rig-layer" src="/brand/jhow-body-chat.webp" alt="" draggable={false} />
      <img ref={armL} className="jhow-rig-layer jhow-rig-arm-left" src="/brand/jhow-arm-left-chat.webp" alt="" draggable={false} />
      <img ref={armR} className="jhow-rig-layer jhow-rig-arm-right" src="/brand/jhow-arm-right-chat.webp" alt="" draggable={false} />
      <div ref={head} className="jhow-rig-head-group">
        <img className="jhow-rig-layer" src="/brand/jhow-head-chat.webp" alt="" draggable={false} />
        <img ref={eyes} className="jhow-rig-layer jhow-rig-eyes" src="/brand/jhow-eyes-chat.webp" alt="" draggable={false} />
        <img ref={lids} className="jhow-rig-layer jhow-rig-lids" src="/brand/jhow-lids-chat.webp" alt="" draggable={false} />
      </div>
    </div>
  );
}
