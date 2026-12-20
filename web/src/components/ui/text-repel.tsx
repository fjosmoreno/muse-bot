"use client";

import { cn } from "@/lib/utils";
import {
    motion,
    useMotionValue,
    useSpring,
    useTransform,
    type MotionValue,
} from "framer-motion";
import { useEffect, useRef } from "react";

interface TextRepelProps {
    /** The text to display */
    text: string;
    /** Additional CSS classes for the container */
    className?: string;
    /** CSS classes applied to each letter */
    letterClassName?: string;
    /** Cursor influence radius in pixels */
    radius?: number;
    /** Maximum displacement strength in pixels */
    strength?: number;
    /** Interaction mode — push letters away or pull them toward the cursor */
    mode?: "repel" | "attract";
    /** Spring stiffness — higher = snappier return */
    stiffness?: number;
    /** Spring damping — lower = bouncier return */
    damping?: number;
    /** Spring mass — higher = heavier feel */
    mass?: number;
}

function RepelLetter({
    letter,
    mouseX,
    mouseY,
    radius,
    strength,
    mode,
    stiffness,
    damping,
    mass,
    className,
}: {
    letter: string;
    mouseX: MotionValue<number>;
    mouseY: MotionValue<number>;
    radius: number;
    strength: number;
    mode: "repel" | "attract";
    stiffness: number;
    damping: number;
    mass: number;
    className?: string;
}) {
    const ref = useRef<HTMLSpanElement>(null);
    const originX = useRef(0);
    const originY = useRef(0);

    const x = useMotionValue(0);
    const y = useMotionValue(0);
    const springX = useSpring(x, { stiffness, damping, mass });
    const springY = useSpring(y, { stiffness, damping, mass });

    // Subtle tilt proportional to horizontal displacement
    const rotate = useTransform(springX, (v) => v * 0.3);

    // Capture original position relative to the container
    useEffect(() => {
        const capture = () => {
            if (!ref.current) return;
            const container = ref.current.closest("[data-text-repel]");
            if (!container) return;
            const cr = container.getBoundingClientRect();
            const lr = ref.current.getBoundingClientRect();
            originX.current = lr.left - cr.left + lr.width / 2;
            originY.current = lr.top - cr.top + lr.height / 2;
        };

        const raf = requestAnimationFrame(capture);
        window.addEventListener("resize", capture);
        return () => {
            cancelAnimationFrame(raf);
            window.removeEventListener("resize", capture);
        };
    }, []);

    // React to cursor position changes via motion value subscriptions
    useEffect(() => {
        const update = () => {
            const mx = mouseX.get();
            const my = mouseY.get();
            const dx = originX.current - mx;
            const dy = originY.current - my;
            const distance = Math.sqrt(dx * dx + dy * dy);

            if (distance < radius && distance > 0) {
                // Quadratic falloff for natural-feeling force
                const force = ((1 - distance / radius) ** 2) * strength;
                const angle = Math.atan2(dy, dx);
                const dir = mode === "attract" ? -1 : 1;
                x.set(Math.cos(angle) * force * dir);
                y.set(Math.sin(angle) * force * dir);
            } else {
                x.set(0);
                y.set(0);
            }
        };

        const unsub1 = mouseX.on("change", update);
        const unsub2 = mouseY.on("change", update);
        return () => {
            unsub1();
            unsub2();
        };
    }, [mouseX, mouseY, radius, strength, mode, x, y]);

    if (letter === " ") {
        return <span className="inline-block whitespace-pre"> </span>;
    }

    return (
        <motion.span
            ref={ref}
            className={cn(
                "inline-block whitespace-pre will-change-transform",
                className
            )}
            style={{ x: springX, y: springY, rotate }}
            aria-hidden
        >
            {letter}
        </motion.span>
    );
}

export function TextRepel({
    text,
    className,
    letterClassName,
    radius = 120,
    strength = 45,
    mode = "repel",
    stiffness = 180,
    damping = 14,
    mass = 0.4,
}: TextRepelProps) {
    const containerRef = useRef<HTMLSpanElement>(null);
    const mouseX = useMotionValue(-9999);
    const mouseY = useMotionValue(-9999);
    const setPointer = (clientX: number, clientY: number) => {
        const rect = containerRef.current?.getBoundingClientRect();
        if (!rect) return;
        mouseX.set(clientX - rect.left);
        mouseY.set(clientY - rect.top);
    };
    const resetPointer = () => {
        mouseX.set(-9999);
        mouseY.set(-9999);
    };

    // Native touch listeners (React touch events can be passive/ignored on some mobile WebViews).
    useEffect(() => {
        const el = containerRef.current;
        if (!el) return;
        const move = (event: TouchEvent) => {
            const touch = event.touches[0];
            if (touch) setPointer(touch.clientX, touch.clientY);
        };
        const end = () => resetPointer();
        el.addEventListener("touchstart", move, { passive: true });
        el.addEventListener("touchmove", move, { passive: true });
        el.addEventListener("touchend", end, { passive: true });
        el.addEventListener("touchcancel", end, { passive: true });
        return () => {
            el.removeEventListener("touchstart", move);
            el.removeEventListener("touchmove", move);
            el.removeEventListener("touchend", end);
            el.removeEventListener("touchcancel", end);
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    return (
        <span
            ref={containerRef}
            data-text-repel
            className={cn(
                "inline-flex flex-wrap items-center justify-center cursor-default select-none",
                className
            )}
            style={{ touchAction: "pan-y" }}
            onPointerMove={(e) => setPointer(e.clientX, e.clientY)}
            onPointerDown={(e) => setPointer(e.clientX, e.clientY)}
            onPointerLeave={resetPointer}
            onPointerCancel={resetPointer}
            onPointerUp={(e) => {
                if (e.pointerType !== "mouse") resetPointer();
            }}
            onTouchStart={(e) => {
                const touch = e.touches[0];
                if (touch) setPointer(touch.clientX, touch.clientY);
            }}
            onTouchMove={(e) => {
                const touch = e.touches[0];
                if (touch) setPointer(touch.clientX, touch.clientY);
            }}
            onTouchEnd={resetPointer}
            onTouchCancel={resetPointer}
        >
            <span className="sr-only">{text}</span>
            {text.split("").map((letter, i) => (
                <RepelLetter
                    key={i}
                    letter={letter}
                    mouseX={mouseX}
                    mouseY={mouseY}
                    radius={radius}
                    strength={strength}
                    mode={mode}
                    stiffness={stiffness}
                    damping={damping}
                    mass={mass}
                    className={letterClassName}
                />
            ))}
        </span>
    );
}
