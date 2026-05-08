# Orbit Foundry

Orbit Foundry is a dependency-free browser instrument for generating animated orbital sculptures. It uses Canvas, deterministic seeded motion, and simple live controls for gravity, turbulence, particle count, and trail length.

## Run Locally

```bash
python3 -m http.server 5173
```

Then open `http://localhost:5173`.

## Controls

- Drag over the canvas to bend the field toward the pointer.
- Adjust sliders to reshape the simulation.
- Use **New System** for a fresh seed.
- Use **Pause** to inspect a frame.
