"use client";

import { useEffect, useRef, type RefObject } from "react";
import { logoPaths } from "./AuthIcon";
import styles from "./AuthScreen.module.css";

const random = (min: number, max: number) => min + Math.random() * (max - min);

function makeParticle(width: number, height: number) {
  return {
    x: random(0, width),
    y: random(0, height),
    vx: random(-0.35, 0.35),
    vy: random(-0.46, 0.46),
    dx: 0,
    dy: 0,
    size: random(15, 35),
    rotation: random(-Math.PI, Math.PI),
    spin: random(-0.009, 0.009),
    opacity: random(0.16, 0.42),
    phase: random(0, Math.PI * 2),
    green: Math.random() < 0.32 ? "#39a989" : "#1a795e",
    orange: Math.random() < 0.28 ? "#f4a052" : "#f6a64c",
  };
}

export default function AuthParticles({ illustration }: { illustration: RefObject<HTMLDivElement | null> }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvasElement = ref.current;
    const artElement = illustration.current;
    const context = canvasElement?.getContext("2d");
    if (!canvasElement || !artElement || !context || typeof Path2D === "undefined") return;

    const canvas = canvasElement;
    const art = artElement;
    const ctx = context;

    const paths = logoPaths.map((path) => new Path2D(path));
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pointer = { x: 0, y: 0, active: false };
    let width = 0;
    let height = 0;
    let particles: ReturnType<typeof makeParticle>[] = [];
    let last = 0;
    let frameId = 0;
    let parallaxX = 0;
    let parallaxY = 0;

    function paint(time: number) {
      const dt = last ? Math.min((time - last) / 16.67, 2) : 1;
      last = time;
      ctx.clearRect(0, 0, width, height);

      for (const particle of particles) {
        if (!motion.matches) {
          const x = particle.x - pointer.x;
          const y = particle.y - pointer.y;
          const distance = Math.hypot(x, y);
          if (pointer.active && distance < 155 && distance > 0) {
            const force = (1 - distance / 155) * 0.78 * dt;
            particle.dx += (x / distance) * force;
            particle.dy += (y / distance) * force;
            particle.rotation += (x / distance) * 0.023 * force;
          }

          const drag = Math.pow(0.94, dt);
          particle.dx *= drag;
          particle.dy *= drag;
          particle.x += (particle.vx + particle.dx + Math.sin(time * 0.00065 + particle.phase) * 0.12) * dt;
          particle.y += (particle.vy + particle.dy + Math.cos(time * 0.0005 + particle.phase) * 0.1) * dt;
          particle.rotation += particle.spin * dt;
          const margin = 45;
          particle.x = (particle.x + width + 3 * margin) % (width + 2 * margin) - margin;
          particle.y = (particle.y + height + 3 * margin) % (height + 2 * margin) - margin;
        }

        ctx.save();
        ctx.translate(particle.x, particle.y);
        ctx.rotate(particle.rotation);
        ctx.scale(particle.size / 80, particle.size / 80);
        ctx.translate(-40, -40);
        ctx.globalAlpha = particle.opacity;
        ctx.fillStyle = particle.green;
        ctx.beginPath();
        ctx.arc(23, 15, 11, 0, 2 * Math.PI);
        ctx.fill();
        ctx.fill(paths[0]);
        ctx.fillStyle = particle.orange;
        ctx.beginPath();
        ctx.arc(58, 15, 11, 0, 2 * Math.PI);
        ctx.fill();
        ctx.fill(paths[1]);
        ctx.fillStyle = "#73bca3";
        ctx.fill(paths[2]);
        ctx.restore();
      }

      if (!motion.matches) {
        const targetX = pointer.active ? (pointer.x / width - 0.5) * 13 : 0;
        const targetY = pointer.active ? (pointer.y / height - 0.5) * 10 : 0;
        parallaxX += (targetX - parallaxX) * 0.045;
        parallaxY += (targetY - parallaxY) * 0.045;
        art.style.setProperty("--auth-parallax", `translate(${parallaxX}px, ${parallaxY}px)`);
        frameId = window.requestAnimationFrame(paint);
      }
    }

    function restart() {
      window.cancelAnimationFrame(frameId);
      last = 0;
      if (motion.matches) art.style.removeProperty("--auth-parallax");
      paint(performance.now());
    }

    function resize() {
      width = window.innerWidth;
      height = window.innerHeight;
      const scale = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = width * scale;
      canvas.height = height * scale;
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      const count = Math.min(75, Math.max(28, Math.round(width * height / 23500)));
      particles = Array.from({ length: count }, () => makeParticle(width, height));
      restart();
    }

    function trackPointer(event: PointerEvent) {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.active = event.pointerType !== "touch";
    }

    function clearPointer() {
      pointer.active = false;
    }

    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", trackPointer);
    window.addEventListener("blur", clearPointer);
    document.documentElement.addEventListener("pointerleave", clearPointer);
    motion.addEventListener("change", restart);
    resize();

    return () => {
      window.cancelAnimationFrame(frameId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", trackPointer);
      window.removeEventListener("blur", clearPointer);
      document.documentElement.removeEventListener("pointerleave", clearPointer);
      motion.removeEventListener("change", restart);
      art.style.removeProperty("--auth-parallax");
    };
  }, [illustration]);

  return <canvas className={styles.particles} ref={ref} aria-hidden="true" />;
}
