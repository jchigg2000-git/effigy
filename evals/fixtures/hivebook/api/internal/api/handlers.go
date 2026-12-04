// Package api is the HTTP surface of hivebook.
package api

import (
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"time"

	"hivebook/internal/ingest"
	"hivebook/internal/inspect"
)

// Server wires the store to the routes.
type Server struct {
	store *inspect.Store
	now   func() time.Time
}

func NewServer(store *inspect.Store) *Server {
	return &Server{store: store, now: time.Now}
}

func (s *Server) Routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/apiaries/{apiary}/yard-sheet", s.yardSheet)
	mux.HandleFunc("GET /api/apiaries/{apiary}/feed-order", s.feedOrder)
	mux.HandleFunc("POST /api/apiaries/{apiary}/ydx", s.uploadYardFile)
	mux.HandleFunc("POST /api/hives/{tag}/inspections", s.recordInspection)
	mux.HandleFunc("POST /api/hives/{tag}/retire", s.retireHive)
	return mux
}

type yardRow struct {
	HiveTag     string  `json:"hiveTag"`
	InspectedAt string  `json:"inspectedAt"`
	MitesPer100 float64 `json:"mitesPer100"`
	SwarmRisk   int     `json:"swarmRisk"`
	QueenRight  bool    `json:"queenRight"`
	WinterReady bool    `json:"winterReady"`
	Advice      string  `json:"advice"`
}

type inspectionBody struct {
	InspectedAt   time.Time `json:"inspectedAt"`
	Queen         string    `json:"queen"`
	BroodFrames   int       `json:"broodFrames"`
	HoneyFrames   int       `json:"honeyFrames"`
	TotalFrames   int       `json:"totalFrames"`
	MitesCounted  int       `json:"mitesCounted"`
	BeesInSample  int       `json:"beesInSample"`
	SwarmCells    int       `json:"swarmCells"`
	SyrupLitres   float64   `json:"syrupLitres"`
	InspectorCall string    `json:"inspectorCall"`
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}

func writeProblem(w http.ResponseWriter, status int, code, detail string) {
	writeJSON(w, status, map[string]string{"code": code, "detail": detail})
}

func (s *Server) yardSheet(w http.ResponseWriter, r *http.Request) {
	apiary := r.PathValue("apiary")
	latest, err := s.store.LatestForApiary(r.Context(), apiary)
	if err != nil {
		slog.Error("yard sheet failed", "apiary", apiary, "err", err)
		writeProblem(w, http.StatusInternalServerError, "yard_sheet_failed", "could not load the yard sheet")
		return
	}
	rows := make([]yardRow, 0, len(latest))
	for _, in := range latest {
		row := yardRow{
			HiveTag:     in.HiveTag,
			InspectedAt: in.InspectedAt.Format(time.DateOnly),
			SwarmRisk:   inspect.SwarmRisk(in),
			QueenRight:  inspect.QueenRight(in),
			WinterReady: inspect.WinterReady(in),
		}
		// A wash that was too small still gets a row; the card says to re-sample.
		if rate, err := inspect.MitesPer100(in.MitesCounted, in.BeesInSample); err == nil {
			row.MitesPer100 = rate
		}
		if advice, err := inspect.Advice(in); err == nil {
			row.Advice = advice
		} else {
			row.Advice = "re-sample: mite wash too small"
		}
		rows = append(rows, row)
	}
	writeJSON(w, http.StatusOK, map[string]any{"apiary": apiary, "hives": rows})
}

// feedOrder sizes the autumn syrup order: what the yard was fed since the
// first of August, plus a fifth for the colonies not yet winter ready.
func (s *Server) feedOrder(w http.ResponseWriter, r *http.Request) {
	apiary := r.PathValue("apiary")
	today := s.now()
	since := time.Date(today.Year(), time.August, 1, 0, 0, 0, 0, time.UTC)
	fed, err := s.store.SyrupFedSince(r.Context(), apiary, since)
	if err != nil {
		writeProblem(w, http.StatusInternalServerError, "feed_order_failed", "could not total the syrup fed")
		return
	}
	latest, err := s.store.LatestForApiary(r.Context(), apiary)
	if err != nil {
		writeProblem(w, http.StatusInternalServerError, "feed_order_failed", "could not read the yard")
		return
	}
	light := 0
	for _, in := range latest {
		if !inspect.WinterReady(in) {
			light++
		}
	}
	const litresPerLightHive = 12.5
	order := fed*0.2 + float64(light)*litresPerLightHive
	writeJSON(w, http.StatusOK, map[string]any{
		"apiary": apiary, "fedSinceAugust": fed, "lightHives": light, "orderLitres": order,
	})
}

func (s *Server) recordInspection(w http.ResponseWriter, r *http.Request) {
	var body inspectionBody
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<16)).Decode(&body); err != nil {
		writeProblem(w, http.StatusBadRequest, "bad_json", "the inspection is not valid JSON")
		return
	}
	in := inspect.Inspection{
		HiveTag: r.PathValue("tag"), InspectedAt: body.InspectedAt, Queen: inspect.QueenStatus(body.Queen),
		BroodFrames: body.BroodFrames, HoneyFrames: body.HoneyFrames, TotalFrames: body.TotalFrames,
		MitesCounted: body.MitesCounted, BeesInSample: body.BeesInSample, SwarmCells: body.SwarmCells,
		SyrupLitres: body.SyrupLitres, InspectorCall: body.InspectorCall,
	}
	id, err := s.store.SaveInspection(r.Context(), in)
	switch {
	case errors.Is(err, inspect.ErrUnknownHive):
		writeProblem(w, http.StatusNotFound, "unknown_hive", "no live hive carries that tag")
	case err != nil:
		writeProblem(w, http.StatusUnprocessableEntity, "rejected", err.Error())
	default:
		writeJSON(w, http.StatusCreated, map[string]int64{"inspectionId": id})
	}
}

func (s *Server) retireHive(w http.ResponseWriter, r *http.Request) {
	err := s.store.RetireHive(r.Context(), r.PathValue("tag"), s.now())
	if errors.Is(err, inspect.ErrUnknownHive) {
		writeProblem(w, http.StatusNotFound, "unknown_hive", "no live hive carries that tag")
		return
	}
	if err != nil {
		writeProblem(w, http.StatusInternalServerError, "retire_failed", "could not retire the hive")
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

// uploadYardFile takes a YDX export. Hives are registered first so the
// visits that follow have something to hang on; the first bad visit stops it.
func (s *Server) uploadYardFile(w http.ResponseWriter, r *http.Request) {
	yf, err := ingest.ParseYardFile(http.MaxBytesReader(w, r.Body, 4<<20))
	var lineErr *ingest.LineError
	if errors.As(err, &lineErr) {
		writeJSON(w, http.StatusUnprocessableEntity, map[string]any{
			"code": "bad_ydx", "line": lineErr.Line, "detail": lineErr.Msg,
		})
		return
	}
	if err != nil {
		writeProblem(w, http.StatusBadRequest, "unreadable", "the upload could not be read")
		return
	}
	if yf.ApiaryCode != r.PathValue("apiary") {
		writeProblem(w, http.StatusConflict, "wrong_yard", "this file was exported from another yard")
		return
	}
	for _, h := range yf.Hives {
		if err := s.store.UpsertHive(r.Context(), h.Tag, yf.ApiaryCode, h.QueenYear); err != nil {
			writeProblem(w, http.StatusInternalServerError, "hive_failed", "could not register hive "+h.Tag)
			return
		}
	}
	saved := 0
	for _, visit := range yf.Visits {
		if _, err := s.store.SaveInspection(r.Context(), visit); err != nil {
			writeJSON(w, http.StatusUnprocessableEntity, map[string]any{
				"code": "visit_rejected", "hiveTag": visit.HiveTag, "saved": saved, "detail": err.Error(),
			})
			return
		}
		saved++
	}
	writeJSON(w, http.StatusOK, map[string]int{"hives": len(yf.Hives), "visits": saved})
}
