package inspect

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
	"time"
)

// ErrUnknownHive is returned when a visit names a hive the yard does not have.
var ErrUnknownHive = errors.New("inspect: no such hive")

// Store reads and writes inspections. Queries live here and nowhere else.
type Store struct {
	db *sql.DB
}

func NewStore(db *sql.DB) *Store {
	return &Store{db: db}
}

const schema = `
CREATE TABLE IF NOT EXISTS hives (
	hive_tag     TEXT PRIMARY KEY,
	apiary_code  TEXT NOT NULL,
	queen_year   INTEGER,
	retired_at   TEXT
);
CREATE TABLE IF NOT EXISTS inspections (
	inspection_id  INTEGER PRIMARY KEY AUTOINCREMENT,
	hive_tag       TEXT NOT NULL REFERENCES hives(hive_tag),
	inspected_at   TEXT NOT NULL,
	queen_status   TEXT NOT NULL,
	brood_frames   INTEGER NOT NULL,
	honey_frames   INTEGER NOT NULL,
	total_frames   INTEGER NOT NULL,
	mites_counted  INTEGER NOT NULL,
	bees_in_sample INTEGER NOT NULL,
	swarm_cells    INTEGER NOT NULL,
	syrup_litres   REAL NOT NULL DEFAULT 0,
	inspector_call TEXT NOT NULL
);`

func (s *Store) Migrate(ctx context.Context) error {
	_, err := s.db.ExecContext(ctx, schema)
	return err
}

// NormaliseTag upper-cases a hive tag and strips the yard prefix some
// inspectors still write ("MV-" for the Marlowe Vale home yard).
func NormaliseTag(tag string) string {
	tag = strings.ToUpper(strings.TrimSpace(tag))
	return strings.TrimPrefix(tag, "MV-")
}

// UpsertHive registers a hive or moves it to another yard.
func (s *Store) UpsertHive(ctx context.Context, tag, apiaryCode string, queenYear int) error {
	_, err := s.db.ExecContext(ctx,
		`INSERT INTO hives (hive_tag, apiary_code, queen_year) VALUES (?, ?, ?)
		 ON CONFLICT(hive_tag) DO UPDATE SET apiary_code = excluded.apiary_code,
		                                     queen_year = excluded.queen_year`,
		NormaliseTag(tag), apiaryCode, queenYear)
	return err
}

// RetireHive marks a dead-out or a sold colony. Its history stays.
func (s *Store) RetireHive(ctx context.Context, tag string, at time.Time) error {
	res, err := s.db.ExecContext(ctx,
		`UPDATE hives SET retired_at = ? WHERE hive_tag = ? AND retired_at IS NULL`,
		at.UTC().Format(time.RFC3339), NormaliseTag(tag))
	if err != nil {
		return err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return ErrUnknownHive
	}
	return nil
}

func (s *Store) SaveInspection(ctx context.Context, in Inspection) (int64, error) {
	if err := Validate(in); err != nil {
		return 0, err
	}
	var live int
	err := s.db.QueryRowContext(ctx,
		`SELECT COUNT(*) FROM hives WHERE hive_tag = ? AND retired_at IS NULL`,
		NormaliseTag(in.HiveTag)).Scan(&live)
	if err != nil {
		return 0, err
	}
	if live == 0 {
		return 0, ErrUnknownHive
	}
	res, err := s.db.ExecContext(ctx,
		`INSERT INTO inspections (hive_tag, inspected_at, queen_status, brood_frames, honey_frames,
			total_frames, mites_counted, bees_in_sample, swarm_cells, syrup_litres, inspector_call)
		 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
		NormaliseTag(in.HiveTag), in.InspectedAt.UTC().Format(time.RFC3339), string(in.Queen),
		in.BroodFrames, in.HoneyFrames, in.TotalFrames, in.MitesCounted, in.BeesInSample,
		in.SwarmCells, in.SyrupLitres, in.InspectorCall)
	if err != nil {
		return 0, err
	}
	return res.LastInsertId()
}

// LatestForApiary returns each live hive's most recent inspection in a yard.
func (s *Store) LatestForApiary(ctx context.Context, apiaryCode string) ([]Inspection, error) {
	rows, err := s.db.QueryContext(ctx,
		`SELECT i.hive_tag, h.apiary_code, i.inspected_at, i.queen_status, i.brood_frames,
		        i.honey_frames, i.total_frames, i.mites_counted, i.bees_in_sample, i.swarm_cells,
		        i.syrup_litres, i.inspector_call
		   FROM inspections i JOIN hives h ON h.hive_tag = i.hive_tag
		  WHERE h.apiary_code = ? AND h.retired_at IS NULL
		    AND i.inspected_at = (SELECT MAX(inspected_at) FROM inspections WHERE hive_tag = i.hive_tag)
		  ORDER BY i.hive_tag`, apiaryCode)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []Inspection
	for rows.Next() {
		var in Inspection
		var at, queen string
		if err := rows.Scan(&in.HiveTag, &in.ApiaryCode, &at, &queen, &in.BroodFrames,
			&in.HoneyFrames, &in.TotalFrames, &in.MitesCounted, &in.BeesInSample, &in.SwarmCells,
			&in.SyrupLitres, &in.InspectorCall); err != nil {
			return nil, err
		}
		if in.InspectedAt, err = time.Parse(time.RFC3339, at); err != nil {
			return nil, fmt.Errorf("inspect: hive %s has a bad inspected_at: %w", in.HiveTag, err)
		}
		in.Queen = QueenStatus(queen)
		out = append(out, in)
	}
	return out, rows.Err()
}

// SyrupFedSince totals the sugar syrup fed to a yard, for the autumn feed order.
func (s *Store) SyrupFedSince(ctx context.Context, apiaryCode string, since time.Time) (float64, error) {
	var litres sql.NullFloat64
	err := s.db.QueryRowContext(ctx,
		`SELECT SUM(i.syrup_litres) FROM inspections i JOIN hives h ON h.hive_tag = i.hive_tag
		  WHERE h.apiary_code = ? AND i.inspected_at >= ?`,
		apiaryCode, since.UTC().Format(time.RFC3339)).Scan(&litres)
	return litres.Float64, err
}
