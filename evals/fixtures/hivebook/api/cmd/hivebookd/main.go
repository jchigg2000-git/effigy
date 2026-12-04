// hivebookd serves the yard sheet: every live hive in an apiary with the
// advice line from its latest inspection.
package main

import (
	"context"
	"database/sql"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	_ "modernc.org/sqlite"

	"hivebook/internal/api"
	"hivebook/internal/inspect"
)

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func run() error {
	db, err := sql.Open("sqlite", envOr("HIVEBOOK_DB", "hivebook.db"))
	if err != nil {
		return err
	}
	defer db.Close()

	store := inspect.NewStore(db)
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := store.Migrate(ctx); err != nil {
		return err
	}

	srv := &http.Server{
		Addr:              envOr("HIVEBOOK_ADDR", ":8417"),
		Handler:           api.NewServer(store).Routes(),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		<-ctx.Done()
		shutdown, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdown)
	}()
	slog.Info("hivebookd listening", "addr", srv.Addr)
	if err := srv.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	slog.Info("hivebookd stopped, the bees are on their own")
	return nil
}

func main() {
	if err := run(); err != nil {
		slog.Error("hivebookd exited", "err", err)
		os.Exit(1)
	}
}
