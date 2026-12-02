package handler_test

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"example.com/{{PACKAGE_NAME}}/internal/domain"
	"example.com/{{PACKAGE_NAME}}/internal/handler"
	"example.com/{{PACKAGE_NAME}}/internal/service"
)

func setupRouter() http.Handler {
	repo := service.NewInMemoryItemRepository()
	svc := service.NewItemService(repo)
	return handler.NewRouter(svc)
}

func TestHealthEndpoint(t *testing.T) {
	router := setupRouter()
	req := httptest.NewRequest(http.MethodGet, "/health", nil)
	rec := httptest.NewRecorder()

	router.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("expected status 200, got %d", rec.Code)
	}
}

func TestItemsLifecycle(t *testing.T) {
	router := setupRouter()

	cases := []struct {
		name       string
		body       string
		wantStatus int
	}{
		{name: "valid item", body: `{"name":"Sensor","price":29.5}`, wantStatus: http.StatusCreated},
		{name: "blank name", body: `{"name":"  ","price":10}`, wantStatus: http.StatusBadRequest},
		{name: "negative price", body: `{"name":"Sensor","price":-1}`, wantStatus: http.StatusBadRequest},
		{name: "malformed json", body: `{bad`, wantStatus: http.StatusBadRequest},
	}

	var createdID string
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodPost, "/items", bytes.NewBufferString(tc.body))
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != tc.wantStatus {
				t.Fatalf("got status %d, want %d: %s", rec.Code, tc.wantStatus, rec.Body.String())
			}
			if rec.Code == http.StatusCreated {
				var item domain.Item
				if err := json.NewDecoder(rec.Body).Decode(&item); err != nil {
					t.Fatalf("decode created item: %v", err)
				}
				createdID = item.ID
			}
		})
	}

	t.Run("get existing item", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/items/"+createdID, nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("expected 200, got %d", rec.Code)
		}
	})

	t.Run("get missing item", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/items/missing", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusNotFound {
			t.Fatalf("expected 404, got %d", rec.Code)
		}
	})

	t.Run("list items", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/items", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("expected 200, got %d", rec.Code)
		}
	})
}
