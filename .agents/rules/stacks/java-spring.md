---
stack: java-spring
extensions: .java
---

# Java & Spring Boot Rules (Auto-Triggered on `.java`)

1. **Hexagonal Architecture**: Keep domain models pure (zero Spring/JPA/OpenAPI imports inside `domain.*`). Separate inbound controllers, application services, and outbound persistence/messaging adapters.
2. **Immutable Contracts**: Use Java `record`s for DTOs and value objects; validate inbound payloads with `@Valid` and map exceptions via `@ControllerAdvice` RFC 7807 `ProblemDetail`.
3. **Transaction Hygiene**: Default services to `@Transactional(readOnly = true)` and mark mutating/outbox operations explicitly with `@Transactional`.
4. **Testing & Coverage**: Run isolated `mvn test` / `mvn verify` with Testcontainers/unit coverage >=80% and zero compiler warnings.
