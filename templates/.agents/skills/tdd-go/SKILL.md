---
name: tdd-go
description: Drives Go Red-Green-Refactor Test-Driven Development using table-driven tests, net/http/httptest, and race-detector coverage verification.
---

# TDD Go Skill

## Overview
This skill executes Test-Driven Development (TDD) for Go 1.22+ services and libraries. It enforces idiomatic table-driven subtests, small interface-based fakes, race detection, and deterministic execution without external test-framework bloat.

## Operational Protocol

1. **Test Placement & Isolation**:
   - Place unit and handler tests alongside production code as `<file>_test.go` (using `package <pkg>_test` for black-box API verification where appropriate).
   - Use `t.Helper()`, `t.TempDir()`, and `t.Cleanup()` for deterministic resource setup and teardown.

2. **Phase 1: Red (Failing Table-Driven Test)**:
   - Define test scenarios in a slice of anonymous structs (`cases := []struct{ name string; ... }{...}`) executed with `t.Run(tc.name, func(t *testing.T) { ... })`.
   - Test HTTP endpoints using `net/http/httptest` (`httptest.NewRequest` + `httptest.NewRecorder`) and stub external I/O via tiny 1-to-3 method interfaces.
   - Run `go test -race ./...` and verify the new test fails as expected.

3. **Phase 2: Green (Minimal Implementation)**:
   - Implement the minimal production logic in `internal/` using explicit error wrapping (`fmt.Errorf("...: %w", err)`) and `context.Context` propagation.
   - Re-run `go test -race ./...` and confirm all subtests pass cleanly.

4. **Phase 3: Refactor & Coverage Verification**:
   - Extract shared test helpers (`t.Helper()`), remove duplicated setup, and run `gofmt -w .` and `go vet ./...`.
   - Verify coverage threshold via `go test -race -coverprofile=coverage.out ./...` and `go tool cover -func=coverage.out`.

## Quality Gate & Verification Checklist
- [ ] Tests use table-driven `t.Run` subtests covering valid, invalid, and error paths.
- [ ] `go test -race ./...` passes with zero data races.
- [ ] `go vet ./...` passes with zero warnings.
- [ ] Domain and service packages meet or exceed 80% statement coverage.
- [ ] Zero emojis in test suites, comments, or production code.
