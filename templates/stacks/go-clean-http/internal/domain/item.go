package domain

import (
	"context"
	"errors"
	"strings"
	"time"
)

var (
	ErrInvalidInput = errors.New("invalid item input")
	ErrNotFound     = errors.New("item not found")
)

// Item represents the core domain entity managed by {{PROJECT_NAME}}.
type Item struct {
	ID        string    `json:"id"`
	Name      string    `json:"name"`
	Price     float64   `json:"price"`
	CreatedAt time.Time `json:"createdAt"`
}

// CreateItemInput holds validated fields for creating a new Item.
type CreateItemInput struct {
	Name  string  `json:"name"`
	Price float64 `json:"price"`
}

// Validate checks domain invariants before persisting an Item.
func (in CreateItemInput) Validate() error {
	if strings.TrimSpace(in.Name) == "" {
		return errors.Join(ErrInvalidInput, errors.New("name is required"))
	}
	if in.Price < 0 {
		return errors.Join(ErrInvalidInput, errors.New("price must be non-negative"))
	}
	return nil
}

// ItemRepository defines persistence operations required by the service layer.
type ItemRepository interface {
	Save(ctx context.Context, item Item) error
	FindByID(ctx context.Context, id string) (Item, error)
	ListAll(ctx context.Context) ([]Item, error)
}
