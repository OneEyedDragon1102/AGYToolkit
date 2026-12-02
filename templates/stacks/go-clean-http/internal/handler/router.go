package handler

import (
	"encoding/json"
	"net/http"

	"example.com/{{PACKAGE_NAME}}/internal/service"
)

const maxRequestBodyBytes = 1 << 20

// NewRouter wires all HTTP endpoints for {{PROJECT_NAME}}.
func NewRouter(itemSvc *service.ItemService) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", handleHealth)

	items := &itemHandler{svc: itemSvc}
	mux.HandleFunc("POST /items", items.create)
	mux.HandleFunc("GET /items", items.list)
	mux.HandleFunc("GET /items/{id}", items.getByID)

	return mux
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}

func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}
