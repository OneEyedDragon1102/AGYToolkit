package service

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"strings"
	"sync"
	"time"

	"example.com/{{PACKAGE_NAME}}/internal/domain"
)

// InMemoryItemRepository provides a concurrency-safe in-memory ItemRepository.
type InMemoryItemRepository struct {
	mu    sync.RWMutex
	items map[string]domain.Item
	order []string
}

// NewInMemoryItemRepository constructs an empty thread-safe repository.
func NewInMemoryItemRepository() *InMemoryItemRepository {
	return &InMemoryItemRepository{
		items: make(map[string]domain.Item),
	}
}

func (r *InMemoryItemRepository) Save(ctx context.Context, item domain.Item) error {
	if err := ctx.Err(); err != nil {
		return fmt.Errorf("save item context: %w", err)
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if _, exists := r.items[item.ID]; !exists {
		r.order = append(r.order, item.ID)
	}
	r.items[item.ID] = item
	return nil
}

func (r *InMemoryItemRepository) FindByID(ctx context.Context, id string) (domain.Item, error) {
	if err := ctx.Err(); err != nil {
		return domain.Item{}, fmt.Errorf("find item context: %w", err)
	}
	r.mu.RLock()
	defer r.mu.RUnlock()
	item, ok := r.items[id]
	if !ok {
		return domain.Item{}, domain.ErrNotFound
	}
	return item, nil
}

func (r *InMemoryItemRepository) ListAll(ctx context.Context) ([]domain.Item, error) {
	if err := ctx.Err(); err != nil {
		return nil, fmt.Errorf("list items context: %w", err)
	}
	r.mu.RLock()
	defer r.mu.RUnlock()
	out := make([]domain.Item, 0, len(r.order))
	for _, id := range r.order {
		if item, ok := r.items[id]; ok {
			out = append(out, item)
		}
	}
	return out, nil
}

// ItemService orchestrates item creation and retrieval use cases.
type ItemService struct {
	repo domain.ItemRepository
}

// NewItemService initializes an ItemService with the provided repository port.
func NewItemService(repo domain.ItemRepository) *ItemService {
	return &ItemService{repo: repo}
}

// Create validates input, generates an identifier, and stores the new Item.
func (s *ItemService) Create(ctx context.Context, input domain.CreateItemInput) (domain.Item, error) {
	if err := input.Validate(); err != nil {
		return domain.Item{}, err
	}
	id, err := newID()
	if err != nil {
		return domain.Item{}, fmt.Errorf("generate item id: %w", err)
	}
	item := domain.Item{
		ID:        id,
		Name:      strings.TrimSpace(input.Name),
		Price:     input.Price,
		CreatedAt: time.Now().UTC(),
	}
	if err := s.repo.Save(ctx, item); err != nil {
		return domain.Item{}, fmt.Errorf("persist item: %w", err)
	}
	return item, nil
}

// FindByID retrieves a single Item by ID.
func (s *ItemService) FindByID(ctx context.Context, id string) (domain.Item, error) {
	return s.repo.FindByID(ctx, id)
}

// ListAll returns all stored Items in insertion order.
func (s *ItemService) ListAll(ctx context.Context) ([]domain.Item, error) {
	return s.repo.ListAll(ctx)
}

func newID() (string, error) {
	buf := make([]byte, 8)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return "itm_" + hex.EncodeToString(buf), nil
}
