---
stack: go
extensions: .go
---

# Go Rules (Auto-Triggered on `.go`)

1. **Idiomatic Contracts**: Accept small consumer-defined interfaces, return concrete structs, and pass `context.Context` as the first parameter of all I/O and service methods.
2. **Explicit Error Wrapping**: Never discard errors (`_ = ...`) or panic for control flow. Wrap with `fmt.Errorf("context: %w", err)` and match with `errors.Is` / `errors.As`.
3. **Concurrency & Server Safety**: Tie goroutine lifetimes to `ctx.Done()`, guard shared state with `sync.Mutex` or channels, and set explicit HTTP timeouts + `http.MaxBytesReader` + graceful `Shutdown(ctx)`.
4. **Testing & Coverage**: Run `gofmt -l .`, `go vet ./...`, and `go test -race -cover ./...` with >=80% coverage and zero data races.
