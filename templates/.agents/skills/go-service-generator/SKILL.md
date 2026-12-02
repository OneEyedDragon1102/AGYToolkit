---
name: go-service-generator
description: Generates idiomatic Go microservices following Clean Architecture (cmd + internal), small consumer-defined interfaces, and explicit error handling.
---

# Go Service Generator Skill

## Overview
This skill provides architectural rules and scaffolding conventions for building Go 1.22+ backend services. It prevents over-abstracted "Java-in-Go" patterns by enforcing Go-native Clean Architecture, explicit error propagation, bounded HTTP servers, and graceful shutdown.

## Operational Protocol

1. **Idiomatic Package Layout (`cmd/` + `internal/`)**:
   - `cmd/<service>/main.go`: Composition root only (reads config, wires repository -> service -> handler, runs `http.Server` with `signal.NotifyContext` graceful shutdown).
   - `internal/domain/`: Pure domain structs, validation methods, sentinel errors (`var ErrNotFound = errors.New(...)`), and small outbound repository interfaces.
   - `internal/service/`: Business use cases accepting `context.Context` as first argument and returning concrete types or domain errors.
   - `internal/handler/`: Transport adapters (`net/http` `http.ServeMux` or router) handling JSON decoding (`DisallowUnknownFields`), `http.MaxBytesReader`, and HTTP status mapping via `errors.Is`.
   - `internal/repository/`: Concrete storage implementations satisfying domain interfaces.

2. **Interface & Dependency Discipline**:
   - Follow "Accept interfaces, return concrete structs": define small 1-to-3 method interfaces at the consumer/domain boundary, not alongside concrete implementations.
   - Never inject framework contexts or global singletons into `internal/domain/`.

3. **Error Handling & Resilience**:
   - Wrap errors with context (`fmt.Errorf("load order %s: %w", id, err)`) and inspect them with `errors.Is` / `errors.As`.
   - Never ignore returned errors (`_ = ...`) on I/O, JSON encoding, or database calls, except explicit best-effort cleanup documented cleanly.

4. **HTTP & Server Hardening**:
   - Always configure `ReadHeaderTimeout`, `ReadTimeout`, `WriteTimeout`, and `IdleTimeout` on `http.Server`.
   - Always bound inbound request payloads (`http.MaxBytesReader`) and close request/response bodies (`defer body.Close()`).

## Quality Gate & Verification Checklist
- [ ] Business logic is isolated in `internal/` with zero transport imports in `internal/domain/`.
- [ ] Every I/O, service, and repository method accepts `ctx context.Context` first.
- [ ] Errors are explicitly wrapped (`%w`) and mapped via `errors.Is` / `errors.As`.
- [ ] `http.Server` sets explicit timeouts and graceful `Shutdown(ctx)`.
- [ ] Files remain modular (<600 lines) with zero emojis in source code.
