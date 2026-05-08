const canvas = document.querySelector("#space");
const context = canvas.getContext("2d");
const controls = {
  gravity: document.querySelector("#gravity"),
  turbulence: document.querySelector("#turbulence"),
  count: document.querySelector("#count"),
  trail: document.querySelector("#trail"),
};
const readout = document.querySelector("#readout");
const velocity = document.querySelector("#velocity");
const drift = document.querySelector("#drift");
const randomize = document.querySelector("#randomize");
const freeze = document.querySelector("#freeze");

let seed = 48291;
let particles = [];
let paused = false;
let lastTime = 0;
let pointer = { x: 0, y: 0, active: false };

function random() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 4294967296;
}

function resize() {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.floor(rect.width * ratio);
  canvas.height = Math.floor(rect.height * ratio);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  reset(false);
}

function reset(newSeed = true) {
  if (newSeed) {
    seed = Math.floor(Math.random() * 99999) + 1000;
  }

  const rect = canvas.getBoundingClientRect();
  const cx = rect.width / 2;
  const cy = rect.height / 2;
  const maxRadius = Math.min(rect.width, rect.height) * 0.42;
  const count = Number(controls.count.value);
  particles = Array.from({ length: count }, (_, index) => {
    const ring = 0.12 + random() * 0.88;
    const angle = random() * Math.PI * 2;
    const radius = maxRadius * ring;
    const speed = 0.22 + random() * 0.78;
    return {
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius,
      angle,
      radius,
      speed,
      size: 1.2 + random() * 2.8,
      hue: [43, 5, 190, 92][index % 4] + random() * 18,
      phase: random() * Math.PI * 2,
    };
  });

  readout.textContent = `Seed ${seed % 100000}`;
}

function drawCore(rect, time) {
  const cx = rect.width / 2;
  const cy = rect.height / 2;
  const pulse = 12 + Math.sin(time / 700) * 3;
  const gradient = context.createRadialGradient(cx, cy, 0, cx, cy, 70);
  gradient.addColorStop(0, "rgba(255, 238, 168, 0.98)");
  gradient.addColorStop(0.25, "rgba(246, 184, 84, 0.68)");
  gradient.addColorStop(1, "rgba(230, 95, 92, 0)");
  context.fillStyle = gradient;
  context.beginPath();
  context.arc(cx, cy, 70, 0, Math.PI * 2);
  context.fill();
  context.fillStyle = "#fff0a7";
  context.beginPath();
  context.arc(cx, cy, pulse, 0, Math.PI * 2);
  context.fill();
}

function render(time) {
  const rect = canvas.getBoundingClientRect();
  const dt = Math.min((time - lastTime) / 16.67, 3) || 1;
  lastTime = time;

  context.fillStyle = `rgba(8, 10, 15, ${Number(controls.trail.value)})`;
  context.fillRect(0, 0, rect.width, rect.height);
  drawCore(rect, time);

  const cx = rect.width / 2;
  const cy = rect.height / 2;
  const gravity = Number(controls.gravity.value);
  const turbulence = Number(controls.turbulence.value);
  let speedSum = 0;
  let driftSum = 0;

  for (const particle of particles) {
    if (!paused) {
      const pull = pointer.active
        ? Math.atan2(pointer.y - particle.y, pointer.x - particle.x) * 0.015
        : 0;
      const wobble = Math.sin(time * 0.0012 * particle.speed + particle.phase) * turbulence;
      particle.angle += (0.0035 + particle.speed * 0.003) * gravity * dt + pull;
      particle.radius += wobble * 0.18 * dt;
      particle.radius = Math.max(28, Math.min(particle.radius, Math.min(rect.width, rect.height) * 0.48));
      particle.x = cx + Math.cos(particle.angle) * particle.radius;
      particle.y = cy + Math.sin(particle.angle) * particle.radius * (0.72 + particle.speed * 0.22);
    }

    speedSum += particle.speed * gravity;
    driftSum += Math.abs(Math.sin(particle.phase + time * 0.001)) * turbulence;
    context.fillStyle = `hsla(${particle.hue}, 82%, 66%, 0.88)`;
    context.beginPath();
    context.arc(particle.x, particle.y, particle.size, 0, Math.PI * 2);
    context.fill();
  }

  velocity.textContent = (speedSum / particles.length).toFixed(2);
  drift.textContent = (driftSum / particles.length).toFixed(2);
  requestAnimationFrame(render);
}

function setPointer(event) {
  const rect = canvas.getBoundingClientRect();
  pointer = {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
    active: true,
  };
}

window.addEventListener("resize", resize);
canvas.addEventListener("pointermove", setPointer);
canvas.addEventListener("pointerleave", () => {
  pointer.active = false;
});
randomize.addEventListener("click", () => reset(true));
freeze.addEventListener("click", () => {
  paused = !paused;
  freeze.textContent = paused ? "Resume" : "Pause";
  freeze.setAttribute("aria-pressed", String(paused));
});
controls.count.addEventListener("input", () => reset(false));

resize();
requestAnimationFrame(render);
