---
stack: ts-tsx
extensions: .ts, .tsx, .mts, .cts
---

# TypeScript & React Rules (Auto-Triggered on `.ts` / `.tsx`)

1. **Strict Type Safety**: Enforce `strict` TypeScript (`noImplicitAny`, `strictNullChecks`). Never bypass types with `any` or unchecked casts unless wrapping an explicit typed boundary.
2. **Boundary Validation**: Validate untrusted JSON, env vars, HTTP bodies, and Kafka/queue payloads with Zod/TypeBox. Guard `parseInt` / `Number` outputs with `Number.isFinite` defaults.
3. **Resource & Concurrency Hygiene**: Clean up timers, connections, and streams in `try...finally`. Avoid unbounded `Promise.all` over large batches; preserve heartbeats and offset ordering in stream consumers.
4. **Testing & Coverage**: Run `npx tsc --noEmit` and isolated unit tests (`npm test` / Vitest) covering happy paths, invalid payloads, and retry/failure branches (>=80% line and branch coverage).
